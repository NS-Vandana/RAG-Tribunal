from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Dict, List, Optional


ADVOCATE_ROLES: Dict[str, float] = {
    "statutory_counsel": 0.15,
    "corporate_counsel": 0.20,
    "risk_privacy_prosecutor": 0.60,
    "business_enablement_defender": 0.60,
}


@dataclass(frozen=True)
class AdvocateBrief:
    role: str
    round_num: int
    stance: str  # ALLOW | ALLOW_WITH_REDACTION | BLOCK | ESCALATE_TO_HUMAN_COUNSEL
    cited_clause_ids: List[str]
    argument: str
    temperature: float
    cost_usd: float = 0.0


@dataclass(frozen=True)
class PanelVerdict:
    final_ruling: str
    swap_check_passed: bool
    escalated_to_human: bool
    dissent_notes: List[str]
    cited_clause_ids: List[str]
    briefs: List[AdvocateBrief]
    total_cost_usd: float
    reason: str

    def to_markdown_table(self) -> str:
        lines = [
            "| Role | Round | Stance | Cited Clauses |",
            "| :--- | :---: | :--- | :--- |",
        ]
        for b in self.briefs:
            clauses = ", ".join(b.cited_clause_ids) if b.cited_clause_ids else "NONE"
            lines.append(f"| `{b.role}` | R{b.round_num} | **{b.stance}** | {clauses} |")
        lines.append(f"\n**Final Ruling:** `{self.final_ruling}` | **Swap Passed:** `{self.swap_check_passed}` | **Cost:** `${self.total_cost_usd:.4f}`")
        return "\n".join(lines)


AdvocateFn = Callable[[str, str, float, List[AdvocateBrief]], Awaitable[AdvocateBrief]]
JudgeFn = Callable[[str, List[AdvocateBrief]], Awaitable[str]]


class AdvocatePanel:
    """Standalone 4-advocate parallel tribunal with cited R2 and order-swapped Senior Judge."""

    def __init__(
        self,
        advocate_fn: AdvocateFn,
        judge_fn: JudgeFn,
        max_panel_cost_usd: float = 0.25,
        timeout_sec: float = 15.0,
    ) -> None:
        self.advocate_fn = advocate_fn
        self.judge_fn = judge_fn
        self.max_panel_cost_usd = max_panel_cost_usd
        self.timeout_sec = timeout_sec

    async def deliberate(self, case_text: str, valid_clauses: List[str]) -> PanelVerdict:
        # Blind Round 1 (parallel async, zero cross-visibility)
        try:
            r1_briefs = await asyncio.wait_for(
                asyncio.gather(
                    *[
                        self.advocate_fn(role, case_text, temp, [])
                        for role, temp in ADVOCATE_ROLES.items()
                    ]
                ),
                timeout=self.timeout_sec,
            )
        except Exception as exc:
            return PanelVerdict(
                final_ruling="ESCALATE_TO_HUMAN_COUNSEL",
                swap_check_passed=False,
                escalated_to_human=True,
                dissent_notes=[f"Round 1 fault: {type(exc).__name__}"],
                cited_clause_ids=[],
                briefs=[],
                total_cost_usd=0.0,
                reason="FAIL_SAFE_TIMEOUT_OR_ERROR",
            )

        total_cost = sum(b.cost_usd for b in r1_briefs)
        if total_cost > self.max_panel_cost_usd:
            return PanelVerdict(
                final_ruling="ESCALATE_TO_HUMAN_COUNSEL",
                swap_check_passed=False,
                escalated_to_human=True,
                dissent_notes=["Budget cap exceeded after Round 1"],
                cited_clause_ids=sorted({c for b in r1_briefs for c in b.cited_clause_ids}),
                briefs=list(r1_briefs),
                total_cost_usd=total_cost,
                reason="FAIL_SAFE_BUDGET_CAP",
            )

        # Round 2: Capped 1-round cross-examination; strip uncited claims
        try:
            r2_raw = await asyncio.wait_for(
                asyncio.gather(
                    *[
                        self.advocate_fn(role, case_text, temp, list(r1_briefs))
                        for role, temp in ADVOCATE_ROLES.items()
                    ]
                ),
                timeout=self.timeout_sec,
            )
        except Exception as exc:
            return PanelVerdict(
                final_ruling="ESCALATE_TO_HUMAN_COUNSEL",
                swap_check_passed=False,
                escalated_to_human=True,
                dissent_notes=[f"Round 2 fault: {type(exc).__name__}"],
                cited_clause_ids=sorted({c for b in r1_briefs for c in b.cited_clause_ids}),
                briefs=list(r1_briefs),
                total_cost_usd=total_cost,
                reason="FAIL_SAFE_ROUND2_ERROR",
            )

        valid_set = set(valid_clauses)
        r2_cited = [b for b in r2_raw if set(b.cited_clause_ids).intersection(valid_set)]
        total_cost += sum(b.cost_usd for b in r2_raw)
        all_briefs = list(r1_briefs) + r2_cited

        # Senior Presiding Judge: Order-Swap Invariance Check
        forward_order = list(all_briefs)
        reverse_order = list(reversed(all_briefs))
        v_fwd = await self.judge_fn(case_text, forward_order)
        v_rev = await self.judge_fn(case_text, reverse_order)

        swap_ok = v_fwd == v_rev
        final = v_fwd if swap_ok else "ESCALATE_TO_HUMAN_COUNSEL"
        cited = sorted({c for b in all_briefs for c in b.cited_clause_ids if c in valid_set})
        dissent = [f"{b.role}: {b.stance}" for b in r1_briefs if b.stance != final]

        return PanelVerdict(
            final_ruling=final,
            swap_check_passed=swap_ok,
            escalated_to_human=(final == "ESCALATE_TO_HUMAN_COUNSEL"),
            dissent_notes=dissent,
            cited_clause_ids=cited,
            briefs=all_briefs,
            total_cost_usd=total_cost,
            reason="STABLE_CONSENSUS" if swap_ok else "FAIL_SAFE_ORDER_SWAP_FLIP",
        )
