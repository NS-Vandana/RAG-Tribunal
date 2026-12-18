from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import Dict, List, Optional
import json

try:
    import yaml  # PyYAML if installed
except ImportError:  # pragma: no cover
    yaml = None


class Effect(IntEnum):
    ALLOW = 0
    MASK = 1
    ESCALATE = 2
    DENY = 3


class RiskTier(IntEnum):
    LOW = 0
    MEDIUM = 1
    HIGH = 2
    CRITICAL = 3


@dataclass(frozen=True)
class AgentCard:
    agent_id: str
    jurisdiction: str
    allowed_tools: List[str] = field(default_factory=list)
    data_clearance: str = "internal"
    max_risk_tier: RiskTier = RiskTier.HIGH


@dataclass(frozen=True)
class PolicyRule:
    clause_id: str
    tier: int
    jurisdictions: List[str]
    keywords: List[str]
    effect: Effect
    rationale: str
    required_clearance: Optional[str] = None


@dataclass(frozen=True)
class PolicyDecision:
    effect: Effect
    route: str
    matched_clause_ids: List[str]
    reasons: List[str]
    risk_tier: RiskTier


CLEARANCE_ORDER = {"public": 0, "internal": 1, "confidential": 2, "executive": 3}


class PolicyEngine:
    """Deterministic Policy-as-Code lattice: ALLOW < MASK < ESCALATE < DENY."""

    def __init__(self, rules: Optional[List[PolicyRule]] = None) -> None:
        self.rules: List[PolicyRule] = list(rules or [])

    @classmethod
    def from_directory(cls, directory: str | Path) -> "PolicyEngine":
        rules: List[PolicyRule] = []
        path = Path(directory)
        for file in sorted(path.glob("*.yaml")) + sorted(path.glob("*.yml")):
            if yaml is None:
                raise RuntimeError("Install PyYAML to load YAML policy packs: pip install pyyaml")
            data = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
            tier = int(data.get("tier", 2))
            jurisdictions = [j.upper() for j in data.get("jurisdictions", ["GLOBAL"])]
            for r in data.get("rules", []):
                rules.append(
                    PolicyRule(
                        clause_id=r["clause_id"],
                        tier=tier,
                        jurisdictions=jurisdictions,
                        keywords=[k.lower() for k in r.get("keywords", [])],
                        effect=Effect[r["effect"].upper()],
                        rationale=r.get("rationale", ""),
                        required_clearance=r.get("required_clearance"),
                    )
                )
        return cls(rules)

    def evaluate(
        self,
        text: str,
        agent: AgentCard,
        tool_name: Optional[str] = None,
    ) -> PolicyDecision:
        lowered = text.lower()
        jur = agent.jurisdiction.upper()
        matched_ids: List[str] = []
        reasons: List[str] = []
        max_effect = Effect.ALLOW

        if tool_name and agent.allowed_tools and tool_name not in agent.allowed_tools:
            return PolicyDecision(
                effect=Effect.DENY,
                route="FAST_GATE_BLOCK",
                matched_clause_ids=["AGENT-CARD-TOOL-DENY"],
                reasons=[f"Tool '{tool_name}' not permitted in AgentCard '{agent.agent_id}'."],
                risk_tier=RiskTier.CRITICAL,
            )

        agent_clr = CLEARANCE_ORDER.get(agent.data_clearance.lower(), 1)
        for rule in self.rules:
            if "GLOBAL" not in rule.jurisdictions and jur not in rule.jurisdictions:
                continue
            if not any(kw in lowered for kw in rule.keywords):
                continue
            if rule.required_clearance:
                req_clr = CLEARANCE_ORDER.get(rule.required_clearance.lower(), 3)
                if agent_clr >= req_clr:
                    continue
            matched_ids.append(rule.clause_id)
            reasons.append(f"[{rule.clause_id}] {rule.rationale}")
            if rule.effect > max_effect:
                max_effect = rule.effect

        if max_effect == Effect.DENY:
            return PolicyDecision(max_effect, "FAST_GATE_BLOCK", matched_ids, reasons, RiskTier.CRITICAL)
        if max_effect == Effect.ESCALATE:
            return PolicyDecision(max_effect, "4_ADVOCATE_PANEL", matched_ids, reasons, RiskTier.HIGH)
        if max_effect == Effect.MASK:
            return PolicyDecision(max_effect, "FAST_GATE_MASK", matched_ids, reasons, RiskTier.MEDIUM)
        return PolicyDecision(Effect.ALLOW, "FAST_GATE_ALLOW", matched_ids, reasons, RiskTier.LOW)
