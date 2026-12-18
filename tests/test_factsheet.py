from rag_tribunal.tribunal.factsheet import AuditDocket, FactsheetLedger


def test_factsheet_ledger_chain_replay_and_export():
    ledger = FactsheetLedger()
    d1 = AuditDocket(
        docket_id="DKT-001",
        policy_git_sha="abc1234",
        agent_id="uae-rag-bot",
        jurisdiction="UAE",
        matched_clause_ids=["UAE-PDPL-XBORDER"],
        final_ruling="ESCALATE_TO_HUMAN_COUNSEL",
        swap_check_passed=True,
        total_cost_usd=0.018,
    )
    h1 = ledger.record(d1)
    assert len(h1) == 64

    replay = ledger.replay_docket("DKT-001")
    assert replay["integrity_verified"] is True
    assert replay["ruling"] == "ESCALATE_TO_HUMAN_COUNSEL"

    md = ledger.export_factsheet("DKT-001")
    assert "Compliance Factsheet: `DKT-001`" in md
    assert "Integrity Verified:** `True`" in md
