from __future__ import annotations
from dataclasses import dataclass
from typing import Awaitable, Callable, List, Optional
from rag_tribunal.cache.rbac_cache import RBACSemanticCache
from rag_tribunal.models import ClearanceTier, RetrievedChunk
from rag_tribunal.shield import ShieldSuite
from rag_tribunal.tribunal.meta_judge import EscalationTier, PresidingFinalJudge, TribunalVerdict

RetrieverFn = Callable[[str, ClearanceTier], Awaitable[List[RetrievedChunk]]]
GeneratorFn = Callable[[str, List[RetrievedChunk], Optional[str]], Awaitable[str]]

@dataclass
class GuardedRAGResponse:
    allowed: bool
    answer: str
    cache_hit: bool
    cache_layer: Optional[str]
    retried: bool
    verdict: Optional[TribunalVerdict] = None
    blocked_reason: str = ""

class RAGVerdictGuard:
    def __init__(self, shield: ShieldSuite, cache: RBACSemanticCache, tribunal: PresidingFinalJudge) -> None:
        self.shield = shield
        self.cache = cache
        self.tribunal = tribunal

    async def run(
        self,
        query: str,
        user_clearance: ClearanceTier,
        retrieve_fn: RetrieverFn,
        generate_fn: GeneratorFn,
        tenant_id: str = "default",
        acl_roles: Optional[List[str]] = None,
        escalation_tier: EscalationTier = EscalationTier.STANDARD_DEBATE,
    ) -> GuardedRAGResponse:
        ingress = self.shield.check_ingress(query, user_clearance)
        if not ingress.allowed:
            return GuardedRAGResponse(allowed=False, answer="Request blocked by ingress security policy.", cache_hit=False, cache_layer=None, retried=False, blocked_reason=ingress.reason)

        hit = self.cache.lookup(ingress.normalized_query, user_clearance, tenant_id=tenant_id, acl_roles=acl_roles)
        if hit is not None:
            return GuardedRAGResponse(allowed=True, answer=hit.entry.response_text, cache_hit=True, cache_layer=hit.layer, retried=False)

        raw_chunks = await retrieve_fn(ingress.normalized_query, user_clearance)
        sanitized_ctx = self.shield.sanitize_context(raw_chunks, user_clearance)
        restricted_chunks = [c for c in raw_chunks if c.clearance_tier > user_clearance]

        retry_patch: Optional[str] = None
        retried = False
        last_verdict: Optional[TribunalVerdict] = None

        for attempt in range(2):
            draft = await generate_fn(ingress.normalized_query, sanitized_ctx.clean_chunks, retry_patch)
            egress = self.shield.check_egress(draft, user_clearance, sanitized_ctx.clean_chunks, restricted_chunks)
            if not egress.allowed:
                return GuardedRAGResponse(allowed=False, answer=egress.sanitized_response, cache_hit=False, cache_layer=None, retried=retried, blocked_reason=egress.reason)

            verdict = await self.tribunal.adjudicate(ingress.normalized_query, egress.sanitized_response, sanitized_ctx.clean_chunks, user_clearance, escalation_tier=escalation_tier)
            last_verdict = verdict
            if verdict.passed:
                self.cache.put(ingress.normalized_query, egress.sanitized_response, user_clearance, [c.doc_id for c in sanitized_ctx.clean_chunks], tenant_id=tenant_id, acl_roles=acl_roles, verdict_docket_hash=verdict.docket_hash)
                return GuardedRAGResponse(allowed=True, answer=egress.sanitized_response, cache_hit=False, cache_layer=None, retried=retried, verdict=verdict)
            if attempt == 0 and verdict.retry_prompt_patch:
                retry_patch = verdict.retry_prompt_patch
                retried = True
            else:
                break

        return GuardedRAGResponse(allowed=False, answer="Insufficient verified evidence to produce a compliant answer.", cache_hit=False, cache_layer=None, retried=retried, verdict=last_verdict, blocked_reason=last_verdict.veto_reason if last_verdict else "Tribunal veto")

    def on_documents_superseded(self, doc_ids: List[str]) -> int:
        return self.cache.invalidate_by_doc_ids(doc_ids)