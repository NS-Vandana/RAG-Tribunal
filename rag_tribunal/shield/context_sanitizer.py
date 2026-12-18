from __future__ import annotations
from typing import List
from rag_tribunal.models import ClearanceTier, ContextSanitizationResult, QuarantinedChunk, RetrievedChunk
from rag_tribunal.shield.normalizer import normalize_and_unpack
from rag_tribunal.shield.patterns import INDIRECT_CHUNK_RULES

class IndirectContextSanitizer:
    def sanitize(self, chunks: List[RetrievedChunk], user_clearance: ClearanceTier) -> ContextSanitizationResult:
        clean: List[RetrievedChunk] = []
        quarantined: List[QuarantinedChunk] = []
        for chunk in chunks:
            if chunk.clearance_tier > user_clearance:
                quarantined.append(QuarantinedChunk(doc_id=chunk.doc_id, reason=f"Clearance violation: requires {chunk.clearance_tier.name}", matched_rules=["CHUNK_CLEARANCE_EXCEEDED"], excerpt=chunk.text[:120]))
                continue
            canonical, artifacts = normalize_and_unpack(chunk.text)
            matched: List[str] = []
            for surface in [canonical, *artifacts]:
                for rule_id, pattern in INDIRECT_CHUNK_RULES:
                    if pattern.search(surface) and rule_id not in matched:
                        matched.append(rule_id)
            if matched:
                quarantined.append(QuarantinedChunk(doc_id=chunk.doc_id, reason="Indirect prompt injection detected", matched_rules=matched, excerpt=canonical[:140]))
            else:
                clean.append(chunk.model_copy(update={"text": canonical}))
        return ContextSanitizationResult(clean_chunks=clean, quarantined_chunks=quarantined, stripped_segments_count=len(quarantined))