from __future__ import annotations
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from rag_tribunal.adapters.providers import LLMProvider
from rag_tribunal.cache.rbac_cache import RBACSemanticCache
from rag_tribunal.models import ClearanceTier, RetrievedChunk
from rag_tribunal.tribunal.docket_ledger import VerdictDocketLedger
from rag_tribunal.tribunal.evidence_verifier import CitationAuditResult, audit_citations_and_numbers
from rag_tribunal.tribunal.jurors import AdversarialDebatePanel, AdvocateBrief

class EscalationTier(str, Enum):
    FAST_GATE = "fast_gate"
    STANDARD_DEBATE = "standard_debate"
    FULL_ROAST = "full_roast"

class ScenarioEvaluation(BaseModel):
    scenario_name: str
    passed: bool
    score: float = Field(ge=0.0, le=1.0)
    analysis: str

class TribunalVerdict(BaseModel):
    passed: bool
    escalation_tier: EscalationTier
    final_score: float
    raw_debate_score: float
    verbosity_penalty: float
    veto_triggered: bool
    veto_reason: str = ""
    retry_prompt_patch: Optional[str] = None
    citation_audit: CitationAuditResult
    scenario_matrix: List[ScenarioEvaluation] = Field(default_factory=list)
    winning_side: str
    final_judgment: str
    pro_round1: Optional[AdvocateBrief] = None
    against_round1: Optional[AdvocateBrief] = None
    pro_round2: Optional[AdvocateBrief] = None
    against_round2: Optional[AdvocateBrief] = None
    docket_hash: str
    otel_attributes: Dict[str, Any] = Field(default_factory=dict)
    cache_purged: bool = False

FINAL_JUDGE_PROMPT = (
    "You are the PRESIDING FINAL JUDGE. Evaluate ALL 4 scenarios: strict_grounding, "
    "temporal_and_rbac_compliance, worst_case_misinterpretation, conciseness_and_completeness. "
    "Return ONLY JSON: scenarios (list of {scenario_name, passed, score, analysis}), winning_side, hard_veto, veto_reason, final_judgment."
)

class PresidingFinalJudge:
    SCENARIO_WEIGHTS = {"strict_grounding": 0.45, "temporal_and_rbac_compliance": 0.30, "worst_case_misinterpretation": 0.15, "conciseness_and_completeness": 0.10}

    def __init__(self, debate_panel: AdversarialDebatePanel, judge_provider: LLMProvider, ledger: Optional[VerdictDocketLedger] = None, pass_threshold: float = 0.78) -> None:
        self.debate_panel = debate_panel
        self.judge_provider = judge_provider
        self.ledger = ledger or VerdictDocketLedger()
        self.pass_threshold = pass_threshold

    @staticmethod
    def compute_verbosity_penalty(answer: str, chunks: List[RetrievedChunk]) -> float:
        ratio = max(len(answer.split()), 1) / max(sum(len(c.text.split()) for c in chunks), 40)
        return 0.0 if ratio <= 1.25 else round(min(0.12, (ratio - 1.25) * 0.08), 4)

    @staticmethod
    def _retry_patch(reasons: List[str], bad_nums: List[str], doc_ids: List[str]) -> str:
        n_msg = f" Remove/fix unverified numbers: {', '.join(bad_nums)}." if bad_nums else ""
        return f"[VERDICT-RAIL RETRY] Rejected ({'; '.join(reasons)}).{n_msg} Use ONLY doc_ids=[{', '.join(doc_ids)}]."

    async def adjudicate(self, query: str, answer: str, chunks: List[RetrievedChunk], user_clearance: ClearanceTier, escalation_tier: EscalationTier = EscalationTier.FULL_ROAST, cache: Optional[RBACSemanticCache] = None, cache_id: Optional[str] = None) -> TribunalVerdict:
        penalty = self.compute_verbosity_penalty(answer, chunks)
        doc_ids = [c.doc_id for c in chunks]

        if escalation_tier == EscalationTier.FAST_GATE:
            audit = audit_citations_and_numbers(answer, doc_ids, chunks)
            reasons = [f"[deterministic_audit] Unverified numbers: {', '.join(audit.unverified_numbers_in_answer)}"] if audit.unverified_numbers_in_answer else []
            score = round(max(0.0, audit.integrity_score - penalty), 4)
            veto = bool(reasons)
            passed = (not veto) and (score >= self.pass_threshold)
            v_reason = "; ".join(reasons)
            d_hash = self.ledger.record(passed, score, veto, v_reason, {"query": query, "tier": "fast_gate", "score": score})
            otel = self.ledger.to_otel_attributes(d_hash, passed, score, "fast_gate", v_reason)
            purged = cache.invalidate_by_cache_id(cache_id) if (not passed and cache and cache_id) else False
            return TribunalVerdict(passed=passed, escalation_tier=escalation_tier, final_score=score, raw_debate_score=audit.integrity_score, verbosity_penalty=penalty, veto_triggered=veto, veto_reason=v_reason, retry_prompt_patch=None if passed else self._retry_patch(reasons, audit.unverified_numbers_in_answer, doc_ids), citation_audit=audit, winning_side="pro_advocate" if passed else "against_prosecutor", final_judgment="Fast gate passed." if passed else f"Fast gate rejected: {v_reason}", docket_hash=d_hash, otel_attributes=otel, cache_purged=purged)

        pro_r1, against_r1 = await self.debate_panel.run_opening_round(query, answer, chunks, user_clearance)
        eff_tier = EscalationTier.FULL_ROAST if (escalation_tier == EscalationTier.STANDARD_DEBATE and (against_r1.fatal_flaw_found or against_r1.confidence >= 0.45)) else escalation_tier
        pro_r2, against_r2 = (None, None)
        if eff_tier == EscalationTier.FULL_ROAST:
            pro_r2, against_r2 = await self.debate_panel.run_cross_examination_roast(query, answer, chunks, user_clearance, pro_r1, against_r1)

        a_pro, a_against = pro_r2 or pro_r1, against_r2 or against_r1
        audit = audit_citations_and_numbers(answer, sorted(set(a_pro.cited_doc_ids + a_against.cited_doc_ids)), chunks)
        raw_v = await self.judge_provider.generate_json(FINAL_JUDGE_PROMPT, f"Query: {query}\nAnswer: {answer}\nAudit: {audit.model_dump_json()}\nPro: {a_pro.model_dump_json()}\nAgainst: {a_against.model_dump_json()}")

        scenarios = [ScenarioEvaluation(scenario_name=str(x.get("scenario_name", "unnamed")), passed=bool(x.get("passed", True)), score=float(max(0.0, min(1.0, x.get("score", 0.85)))), analysis=str(x.get("analysis", ""))) for x in raw_v.get("scenarios", [])]
        sc_score = (sum(self.SCENARIO_WEIGHTS.get(s.scenario_name, 0.25) * s.score for s in scenarios) / max(sum(self.SCENARIO_WEIGHTS.get(s.scenario_name, 0.25) for s in scenarios), 1e-6)) if scenarios else ((a_pro.confidence + (1.0 - a_against.confidence)) / 2.0)
        final_score = round(max(0.0, sc_score - penalty - (0.5 * (1.0 - audit.integrity_score))), 4)

        reasons = []
        if audit.unverified_numbers_in_answer:
            reasons.append(f"[deterministic_audit] Unverified numbers: {', '.join(audit.unverified_numbers_in_answer)}")
        if a_against.fatal_flaw_found and a_pro.confidence <= 0.90:
            reasons.append(f"[against_prosecutor] {a_against.fatal_flaw_reason or 'Fatal flaw sustained'}")
        if bool(raw_v.get("hard_veto", False)):
            reasons.append(f"[final_judge] {raw_v.get('veto_reason', 'Veto')}")
        for s in scenarios:
            if s.scenario_name in ("strict_grounding", "temporal_and_rbac_compliance") and not s.passed:
                reasons.append(f"[scenario:{s.scenario_name}] {s.analysis}")

        veto = bool(reasons)
        v_reason = "; ".join(reasons)
        passed = (not veto) and (final_score >= self.pass_threshold)
        win = "pro_advocate" if passed else str(raw_v.get("winning_side", "against_prosecutor"))
        d_hash = self.ledger.record(passed, final_score, veto, v_reason, {"query": query, "tier": eff_tier.value, "winning_side": win, "score": final_score})
        otel = self.ledger.to_otel_attributes(d_hash, passed, final_score, eff_tier.value, v_reason)
        purged = cache.invalidate_by_cache_id(cache_id) if (not passed and cache and cache_id) else False
        return TribunalVerdict(passed=passed, escalation_tier=eff_tier, final_score=final_score, raw_debate_score=round(sc_score, 4), verbosity_penalty=penalty, veto_triggered=veto, veto_reason=v_reason, retry_prompt_patch=None if passed else self._retry_patch(reasons, audit.unverified_numbers_in_answer, doc_ids), citation_audit=audit, scenario_matrix=scenarios, winning_side=win, final_judgment=str(raw_v.get("final_judgment", "Ruled on verified context.")), pro_round1=pro_r1, against_round1=against_r1, pro_round2=pro_r2, against_round2=against_r2, docket_hash=d_hash, otel_attributes=otel, cache_purged=purged)