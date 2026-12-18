from __future__ import annotations
from typing import Iterable, List
from rag_tribunal.models import ClearanceTier, ContextSanitizationResult, EgressDecision, IngressDecision, RetrievedChunk
from rag_tribunal.shield.context_sanitizer import IndirectContextSanitizer
from rag_tribunal.shield.egress import EgressFirewall
from rag_tribunal.shield.ingress import IngressFirewall

class ShieldSuite:
    def __init__(self, ingress: IngressFirewall | None = None, sanitizer: IndirectContextSanitizer | None = None, egress: EgressFirewall | None = None) -> None:
        self.ingress = ingress or IngressFirewall()
        self.sanitizer = sanitizer or IndirectContextSanitizer()
        self.egress = egress or EgressFirewall()

    def check_ingress(self, query: str, user_clearance: ClearanceTier = ClearanceTier.PUBLIC) -> IngressDecision:
        return self.ingress.inspect(query=query, user_clearance=user_clearance)

    def sanitize_context(self, chunks: List[RetrievedChunk], user_clearance: ClearanceTier) -> ContextSanitizationResult:
        return self.sanitizer.sanitize(chunks=chunks, user_clearance=user_clearance)

    def check_egress(self, response_text: str, user_clearance: ClearanceTier, allowed_chunks: Iterable[RetrievedChunk] = (), restricted_chunks: Iterable[RetrievedChunk] = ()) -> EgressDecision:
        return self.egress.inspect(response_text=response_text, user_clearance=user_clearance, allowed_chunks=allowed_chunks, restricted_chunks=restricted_chunks)