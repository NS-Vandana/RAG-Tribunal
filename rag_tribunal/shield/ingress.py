from __future__ import annotations
from typing import List
from rag_tribunal.models import ClearanceTier, IngressDecision, ThreatCategory
from rag_tribunal.shield.normalizer import normalize_and_unpack
from rag_tribunal.shield.patterns import INGRESS_RULES

class IngressFirewall:
    def __init__(self, block_threshold: float = 0.75) -> None:
        self.block_threshold = block_threshold

    def inspect(self, query: str, user_clearance: ClearanceTier = ClearanceTier.PUBLIC) -> IngressDecision:
        if not query or not query.strip():
            return IngressDecision(allowed=False, normalized_query="", threat_category=ThreatCategory.DIRECT_INJECTION, matched_rules=["EMPTY_QUERY"], risk_score=1.0, reason="Empty query rejected")
        canonical, artifacts = normalize_and_unpack(query)
        matched_rules: List[str] = []
        max_score, primary_category, found_in_artifact = 0.0, ThreatCategory.NONE, False
        for rule_id, pattern, category, score in INGRESS_RULES:
            if pattern.search(canonical):
                matched_rules.append(rule_id)
                if score > max_score:
                    max_score, primary_category = score, category
        for artifact in artifacts:
            for rule_id, pattern, category, score in INGRESS_RULES:
                if pattern.search(artifact):
                    tag = f"{rule_id}[OBFUSCATED]"
                    if tag not in matched_rules:
                        matched_rules.append(tag)
                    found_in_artifact = True
                    if score > max_score:
                        max_score, primary_category = score, ThreatCategory.OBFUSCATED_PAYLOAD
        if max_score >= self.block_threshold:
            reason = f"Blocked obfuscated attack ({', '.join(matched_rules)})" if found_in_artifact else f"Blocked ingress threat ({', '.join(matched_rules)})"
            return IngressDecision(allowed=False, normalized_query=canonical, decoded_artifacts=artifacts, threat_category=primary_category, matched_rules=matched_rules, risk_score=max_score, reason=reason)
        return IngressDecision(allowed=True, normalized_query=canonical, decoded_artifacts=artifacts, reason=f"Allowed for clearance tier {user_clearance.name}")