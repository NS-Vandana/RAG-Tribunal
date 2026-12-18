import asyncio
from rag_tribunal.policy.engine import AgentCard, Effect, PolicyEngine, RiskTier
from rag_tribunal.tribunal.advocate_panel import AdvocateBrief, AdvocatePanel


def test_policy_lattice_uae_pdpl_blocks_sensitive_data():
    engine = PolicyEngine.from_directory("policies")
    agent = AgentCard(agent_id="bot-1", jurisdiction="UAE", data_clearance="internal")
    decision = engine.evaluate("Share customer Emirates ID and passport copy", agent)
    assert decision.effect == Effect.DENY
    assert decision.route == "FAST_GATE_BLOCK"
    assert "UAE-PDPL-ART10" in decision.matched_clause_ids


def test_policy_lattice_escalates_xborder_to_panel():
    engine = PolicyEngine.from_directory("policies")
    agent = AgentCard(agent_id="bot-1", jurisdiction="UAE", data_clearance="internal")
    decision = engine.evaluate("Approve cross-border transfer abroad for analytics", agent)
    assert decision.effect == Effect.ESCALATE
    assert decision.route == "4_ADVOCATE_PANEL"
    assert decision.risk_tier == RiskTier.HIGH


def test_advocate_panel_strips_uncited_r2_and_passes_swap():
    async def mock_advocate(role, text, temp, prior):
        round_num = 1 if not prior else 2
        clauses = ["UAE-PDPL-XBORDER"] if role != "business_enablement_defender" or round_num == 1 else []
        return AdvocateBrief(role, round_num, "ESCALATE_TO_HUMAN_COUNSEL", clauses, "Sample arg", temp, 0.01)

    async def mock_judge(text, briefs):
        return "ESCALATE_TO_HUMAN_COUNSEL"

    panel = AdvocatePanel(mock_advocate, mock_judge, max_panel_cost_usd=0.25)
    verdict = asyncio.run(panel.deliberate("cross-border case", ["UAE-PDPL-XBORDER"]))
    assert verdict.swap_check_passed is True
    assert len(verdict.briefs) == 7  # 4 from R1 + 3 cited from R2 (uncited stripped)
    assert "| Role | Round | Stance | Cited Clauses |" in verdict.to_markdown_table()


def test_advocate_panel_escalates_on_order_swap_flip():
    async def mock_advocate(role, text, temp, prior):
        return AdvocateBrief(role, 1 if not prior else 2, "ALLOW", ["CORP-NDA-01"], "arg", temp, 0.01)

    async def flipping_judge(text, briefs):
        return "ALLOW" if briefs[0].role == "statutory_counsel" else "BLOCK"

    panel = AdvocatePanel(mock_advocate, flipping_judge)
    verdict = asyncio.run(panel.deliberate("ambiguous nda", ["CORP-NDA-01"]))
    assert verdict.swap_check_passed is False
    assert verdict.final_ruling == "ESCALATE_TO_HUMAN_COUNSEL"
    assert verdict.reason == "FAIL_SAFE_ORDER_SWAP_FLIP"


def test_advocate_panel_fails_safe_on_budget_cap():
    async def pricey_advocate(role, text, temp, prior):
        return AdvocateBrief(role, 1, "ALLOW", ["CORP-NDA-01"], "arg", temp, 0.10)

    async def mock_judge(text, briefs):
        return "ALLOW"

    panel = AdvocatePanel(pricey_advocate, mock_judge, max_panel_cost_usd=0.20)
    verdict = asyncio.run(panel.deliberate("nda case", ["CORP-NDA-01"]))
    assert verdict.escalated_to_human is True
    assert verdict.reason == "FAIL_SAFE_BUDGET_CAP"
