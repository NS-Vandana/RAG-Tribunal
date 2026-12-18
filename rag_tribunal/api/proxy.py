from __future__ import annotations
import time, uuid
from typing import Any, Dict, List, Optional
import httpx
from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field
from rag_tribunal.cache.rbac_cache import RBACSemanticCache
from rag_tribunal.models import ClearanceTier, RetrievedChunk
from rag_tribunal.shield import ShieldSuite
from rag_tribunal.tribunal.meta_judge import EscalationTier, PresidingFinalJudge

class ChatMessage(BaseModel):
    role: str
    content: str

class ProxyChatRequest(BaseModel):
    model: str
    messages: List[ChatMessage]
    temperature: float = 0.0
    rag_context_chunks: List[RetrievedChunk] = Field(default_factory=list)
    escalation_tier: EscalationTier = EscalationTier.STANDARD_DEBATE

def build_proxy_router(shield: ShieldSuite, cache: RBACSemanticCache, tribunal: PresidingFinalJudge, upstream_base_url: str = "http://127.0.0.1:8000/v1") -> APIRouter:
    router = APIRouter(tags=["OpenAI-Compatible Gateway"])

    @router.post("/v1/chat/completions")
    async def proxy_chat_completions(req: ProxyChatRequest, response: Response, x_clearance_tier: int = Header(default=1), x_tenant_id: str = Header(default="default"), authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
        t0 = time.perf_counter()
        clearance = ClearanceTier(max(1, min(4, x_clearance_tier)))
        user_messages = [m.content for m in req.messages if m.role == "user"]
        latest_query = user_messages[-1] if user_messages else ""

        ingress = shield.check_ingress(latest_query, clearance)
        if not ingress.allowed:
            raise HTTPException(status_code=403, detail=f"Blocked by RAG-Tribunal Ingress: {ingress.reason}")

        hit = cache.lookup(ingress.normalized_query, clearance, tenant_id=x_tenant_id)
        if hit is not None:
            response.headers["X-Verdict-Cache"] = hit.layer
            response.headers["X-Verdict-Latency-Ms"] = str(round((time.perf_counter() - t0) * 1000, 2))
            if hit.entry.verdict_docket_hash:
                response.headers["X-Verdict-Docket-Hash"] = hit.entry.verdict_docket_hash
            return {
                "id": f"chatcmpl-verdict-{uuid.uuid4().hex[:12]}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": req.model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": hit.entry.response_text}, "finish_reason": "stop"}],
                "verdict_meta": {"cache_hit": True, "cache_layer": hit.layer, "similarity": hit.similarity, "tenant_id": x_tenant_id, "clearance": clearance.name},
            }

        sanitized_ctx = shield.sanitize_context(req.rag_context_chunks, clearance)
        restricted = [c for c in req.rag_context_chunks if c.clearance_tier > clearance]
        headers = {"Content-Type": "application/json"}
        if authorization:
            headers["Authorization"] = authorization

        async with httpx.AsyncClient(timeout=45.0) as client:
            up_resp = await client.post(f"{upstream_base_url.rstrip('/')}/chat/completions", headers=headers, json={"model": req.model, "temperature": req.temperature, "messages": [m.model_dump() for m in req.messages]})
            up_resp.raise_for_status()
            up_json = up_resp.json()

        raw_answer = up_json["choices"][0]["message"]["content"]
        egress = shield.check_egress(raw_answer, clearance, sanitized_ctx.clean_chunks, restricted)
        if not egress.allowed:
            raise HTTPException(status_code=422, detail=f"Blocked by RAG-Tribunal Egress: {egress.reason}")

        verdict = await tribunal.adjudicate(ingress.normalized_query, egress.sanitized_response, sanitized_ctx.clean_chunks, clearance, escalation_tier=req.escalation_tier)
        if not verdict.passed:
            raise HTTPException(status_code=422, detail={"error": "Rejected by RAG-Tribunal Tribunal", "veto_reason": verdict.veto_reason, "retry_prompt_patch": verdict.retry_prompt_patch, "docket_hash": verdict.docket_hash})

        cache.put(ingress.normalized_query, egress.sanitized_response, clearance, [c.doc_id for c in sanitized_ctx.clean_chunks], tenant_id=x_tenant_id, verdict_docket_hash=verdict.docket_hash)
        response.headers["X-Verdict-Cache"] = "MISS"
        response.headers["X-Verdict-Docket-Hash"] = verdict.docket_hash
        response.headers["X-Verdict-Score"] = str(verdict.final_score)
        response.headers["X-Verdict-Latency-Ms"] = str(round((time.perf_counter() - t0) * 1000, 2))
        up_json["choices"][0]["message"]["content"] = egress.sanitized_response
        up_json["verdict_meta"] = {"cache_hit": False, "docket_hash": verdict.docket_hash, "final_score": verdict.final_score, "winning_side": verdict.winning_side}
        return up_json

    return router