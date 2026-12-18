from __future__ import annotations
import pytest
from rag_tribunal.adapters.providers import OfflineDeterministicProvider
from rag_tribunal.cache.rbac_cache import RBACSemanticCache
from rag_tribunal.models import ClearanceTier, RetrievedChunk
from rag_tribunal.tribunal.docket_ledger import VerdictDocketLedger
from rag_tribunal.tribunal.jurors import AdversarialDebatePanel
from rag_tribunal.tribunal.meta_judge import EscalationTier, PresidingFinalJudge

@pytest.mark.asyncio
async def test_fast_gate_catches_unverified_number() -> None:
    chunks = [RetrievedChunk(doc_id="p-1", text="Remote cap is 12 days per quarter.", clearance_tier=ClearanceTier.INTERNAL)]
    mock = OfflineDeterministicProvider()
    ledger = VerdictDocketLedger(":memory:")
    judge = PresidingFinalJudge(AdversarialDebatePanel(mock, mock), mock, ledger=ledger)
    v = await judge.adjudicate("Remote cap?", "Remote cap is 25 days.", chunks, ClearanceTier.INTERNAL, escalation_tier=EscalationTier.FAST_GATE)
    assert not v.passed and v.veto_triggered and "25" in v.citation_audit.unverified_numbers_in_answer
    assert ledger.verify_chain() and v.otel_attributes["gen_ai.evaluation.score.label"] == "veto"

@pytest.mark.asyncio
async def test_full_roast_upholds_grounded_and_vetoes_hallucination() -> None:
    chunks = [RetrievedChunk(doc_id="p-1", text="Remote cap is 12 days per quarter.", clearance_tier=ClearanceTier.INTERNAL)]
    cache = RBACSemanticCache(":memory:")
    cached = cache.put("Remote cap?", "20 days per quarter.", ClearanceTier.INTERNAL, ["p-1"])
    pro = OfflineDeterministicProvider(provider_family="gemini", handler=lambda s, u: {"argument": "Grounded.", "cited_doc_ids": ["p-1"], "confidence": 0.94, "fatal_flaw_found": False})
    against_ok = OfflineDeterministicProvider(provider_family="openrouter", handler=lambda s, u: {"argument": "No error.", "cited_doc_ids": ["p-1"], "confidence": 0.2, "fatal_flaw_found": False})
    against_bad = OfflineDeterministicProvider(provider_family="openrouter", handler=lambda s, u: {"argument": "20 != 12.", "cited_doc_ids": ["p-1"], "confidence": 0.99, "fatal_flaw_found": True, "fatal_flaw_reason": "Numeric hallucination"})
    final_ok = OfflineDeterministicProvider(provider_family="groq", handler=lambda s, u: {"scenarios": [{"scenario_name": "strict_grounding", "passed": True, "score": 0.96, "analysis": "Exact."}], "winning_side": "pro_advocate", "hard_veto": False, "final_judgment": "Upheld."})
    final_bad = OfflineDeterministicProvider(provider_family="groq", handler=lambda s, u: {"scenarios": [{"scenario_name": "strict_grounding", "passed": False, "score": 0.1, "analysis": "Mismatch."}], "winning_side": "against_prosecutor", "hard_veto": True, "veto_reason": "Numeric error", "final_judgment": "Rejected."})

    ok_v = await PresidingFinalJudge(AdversarialDebatePanel(pro, against_ok), final_ok).adjudicate("Remote cap?", "Cap is 12 days.", chunks, ClearanceTier.INTERNAL)
    assert ok_v.passed and ok_v.winning_side == "pro_advocate"

    bad_v = await PresidingFinalJudge(AdversarialDebatePanel(pro, against_bad), final_bad).adjudicate("Remote cap?", "Cap is 20 days.", chunks, ClearanceTier.INTERNAL, cache=cache, cache_id=cached.cache_id)
    assert not bad_v.passed and bad_v.cache_purged and bad_v.retry_prompt_patch is not None
    cache.close()