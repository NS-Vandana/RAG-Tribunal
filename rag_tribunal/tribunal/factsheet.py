from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Dict, List


@dataclass(frozen=True)
class AuditDocket:
    docket_id: str
    policy_git_sha: str
    agent_id: str
    jurisdiction: str
    matched_clause_ids: List[str]
    final_ruling: str
    swap_check_passed: bool
    total_cost_usd: float
    prev_hash: str = "GENESIS"

    def compute_hash(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()


class FactsheetLedger:
    """In-memory / JSONL-backed tamper-evident docket replay & factsheet exporter."""

    def __init__(self) -> None:
        self._dockets: Dict[str, Dict[str, Any]] = {}
        self._last_hash: str = "GENESIS"

    def record(self, docket: AuditDocket) -> str:
        linked = AuditDocket(
            docket_id=docket.docket_id,
            policy_git_sha=docket.policy_git_sha,
            agent_id=docket.agent_id,
            jurisdiction=docket.jurisdiction,
            matched_clause_ids=docket.matched_clause_ids,
            final_ruling=docket.final_ruling,
            swap_check_passed=docket.swap_check_passed,
            total_cost_usd=docket.total_cost_usd,
            prev_hash=self._last_hash,
        )
        chain_hash = linked.compute_hash()
        self._dockets[linked.docket_id] = {**asdict(linked), "chain_hash": chain_hash}
        self._last_hash = chain_hash
        return chain_hash

    def replay_docket(self, docket_id: str) -> Dict[str, Any]:
        entry = self._dockets[docket_id]
        raw = {k: v for k, v in entry.items() if k != "chain_hash"}
        recomputed = hashlib.sha256(json.dumps(raw, sort_keys=True).encode("utf-8")).hexdigest()
        return {
            "docket_id": docket_id,
            "integrity_verified": recomputed == entry["chain_hash"],
            "chain_hash": entry["chain_hash"],
            "recomputed_hash": recomputed,
            "ruling": entry["final_ruling"],
        }

    def export_factsheet(self, docket_id: str) -> str:
        entry = self._dockets[docket_id]
        replay = self.replay_docket(docket_id)
        return (
            f"# Compliance Factsheet: `{docket_id}`\n"
            f"- **Agent ID:** `{entry['agent_id']}` ({entry['jurisdiction']})\n"
            f"- **Policy SHA:** `{entry['policy_git_sha']}`\n"
            f"- **Matched Clauses:** `{', '.join(entry['matched_clause_ids']) or 'NONE'}`\n"
            f"- **Final Ruling:** **{entry['final_ruling']}**\n"
            f"- **Order-Swap Passed:** `{entry['swap_check_passed']}`\n"
            f"- **Panel Cost:** `${entry['total_cost_usd']:.4f}`\n"
            f"- **Integrity Verified:** `{replay['integrity_verified']}`\n"
            f"- **SHA-256 Chain Hash:** `{entry['chain_hash']}`\n"
        )
