from __future__ import annotations
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from rag_tribunal.adapters.providers import OfflineDeterministicProvider
from rag_tribunal.api.proxy import build_proxy_router
from rag_tribunal.cache.rbac_cache import RBACSemanticCache
from rag_tribunal.models import ClearanceTier, ContextSanitizationResult, EgressDecision, IngressDecision, RetrievedChunk
from rag_tribunal.shield import ShieldSuite
from rag_tribunal.tribunal.docket_ledger import VerdictDocketLedger
from rag_tribunal.tribunal.jurors import AdversarialDebatePanel
from rag_tribunal.tribunal.meta_judge import EscalationTier, PresidingFinalJudge, TribunalVerdict

class IngressRequest(BaseModel):
    query: str
    user_clearance: ClearanceTier = ClearanceTier.PUBLIC

class ContextSanitizeRequest(BaseModel):
    chunks: List[RetrievedChunk]
    user_clearance: ClearanceTier = ClearanceTier.PUBLIC

class EgressRequest(BaseModel):
    response_text: str
    user_clearance: ClearanceTier = ClearanceTier.PUBLIC
    allowed_chunks: List[RetrievedChunk] = Field(default_factory=list)
    restricted_chunks: List[RetrievedChunk] = Field(default_factory=list)

class CacheLookupRequest(BaseModel):
    query: str
    user_clearance: ClearanceTier = ClearanceTier.PUBLIC
    tenant_id: str = "default"
    acl_roles: Optional[List[str]] = None

class CacheInvalidateRequest(BaseModel):
    doc_ids: List[str]

class EvaluateAndCacheRequest(BaseModel):
    query: str
    candidate_answer: str
    user_clearance: ClearanceTier = ClearanceTier.PUBLIC
    tenant_id: str = "default"
    acl_roles: Optional[List[str]] = None
    allowed_chunks: List[RetrievedChunk] = Field(default_factory=list)
    restricted_chunks: List[RetrievedChunk] = Field(default_factory=list)
    escalation_tier: EscalationTier = EscalationTier.STANDARD_DEBATE
    store_on_pass: bool = True

class EvaluateAndCacheResponse(BaseModel):
    egress: EgressDecision
    verdict: TribunalVerdict
    cached_id: Optional[str] = None

def create_app(shield: Optional[ShieldSuite] = None, cache: Optional[RBACSemanticCache] = None, tribunal: Optional[PresidingFinalJudge] = None) -> FastAPI:
    app = FastAPI(title="RAG-Tribunal Sidecar Gateway", version="1.0.0")
    shield_inst = shield or ShieldSuite()
    cache_inst = cache or RBACSemanticCache(db_path=":memory:")
    if tribunal is None:
        pro_m = OfflineDeterministicProvider("pro-mock", "mock", lambda s, u: {"argument": "Grounded.", "cited_doc_ids": ["doc-1"], "confidence": 0.92, "fatal_flaw_found": False})
        ag_m = OfflineDeterministicProvider("against-mock", "mock", lambda s, u: {"argument": "Clean.", "cited_doc_ids": ["doc-1"], "confidence": 0.15, "fatal_flaw_found": False})
        jg_m = OfflineDeterministicProvider("judge-mock", "mock", lambda s, u: {"scenarios": [{"scenario_name": "strict_grounding", "passed": True, "score": 0.95, "analysis": "Verified."}], "winning_side": "pro_advocate", "hard_veto": False, "final_judgment": "Upheld."})
        tribunal_inst = PresidingFinalJudge(AdversarialDebatePanel(pro_m, ag_m), jg_m, VerdictDocketLedger(":memory:"))
    else:
        tribunal_inst = tribunal

    app.include_router(build_proxy_router(shield_inst, cache_inst, tribunal_inst))

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "service": "RAG-Tribunal", "version": "1.0.0"}

    @app.post("/v1/shield/ingress", response_model=IngressDecision)
    async def check_ingress(req: IngressRequest) -> IngressDecision:
        return shield_inst.check_ingress(req.query, req.user_clearance)

    @app.post("/v1/shield/context", response_model=ContextSanitizationResult)
    async def sanitize_context(req: ContextSanitizeRequest) -> ContextSanitizationResult:
        return shield_inst.sanitize_context(req.chunks, req.user_clearance)

    @app.post("/v1/shield/egress", response_model=EgressDecision)
    async def check_egress(req: EgressRequest) -> EgressDecision:
        return shield_inst.check_egress(req.response_text, req.user_clearance, req.allowed_chunks, req.restricted_chunks)

    @app.post("/v1/cache/lookup")
    async def cache_lookup(req: CacheLookupRequest) -> dict:
        ingress = shield_inst.check_ingress(req.query, req.user_clearance)
        if not ingress.allowed:
            raise HTTPException(status_code=403, detail=ingress.reason)
        hit = cache_inst.lookup(ingress.normalized_query, req.user_clearance, tenant_id=req.tenant_id, acl_roles=req.acl_roles)
        if hit is None:
            return {"hit": False}
        return {"hit": True, "layer": hit.layer, "similarity": hit.similarity, "entry": hit.entry.model_dump()}

    @app.post("/v1/cache/invalidate")
    async def cache_invalidate(req: CacheInvalidateRequest) -> dict:
        return {"purged_count": cache_inst.invalidate_by_doc_ids(req.doc_ids)}

    @app.post("/v1/evaluate", response_model=EvaluateAndCacheResponse)
    async def evaluate_and_cache(req: EvaluateAndCacheRequest) -> EvaluateAndCacheResponse:
        egress = shield_inst.check_egress(req.candidate_answer, req.user_clearance, req.allowed_chunks, req.restricted_chunks)
        verdict = await tribunal_inst.adjudicate(req.query, egress.sanitized_response, req.allowed_chunks, req.user_clearance, escalation_tier=req.escalation_tier)
        cached_id: Optional[str] = None
        if egress.allowed and verdict.passed and req.store_on_pass:
            entry = cache_inst.put(req.query, egress.sanitized_response, req.user_clearance, [c.doc_id for c in req.allowed_chunks], tenant_id=req.tenant_id, acl_roles=req.acl_roles, verdict_docket_hash=verdict.docket_hash)
            cached_id = entry.cache_id
        return EvaluateAndCacheResponse(egress=egress, verdict=verdict, cached_id=cached_id)

    return app

app = create_app()