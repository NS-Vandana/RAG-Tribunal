from __future__ import annotations
import hashlib, json
from datetime import datetime, timezone
from typing import Any, Dict
import duckdb

class VerdictDocketLedger:
    def __init__(self, db_path: str = ":memory:") -> None:
        self.conn = duckdb.connect(database=db_path)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS verdict_dockets (
                seq INTEGER PRIMARY KEY,
                timestamp_utc VARCHAR NOT NULL,
                passed BOOLEAN NOT NULL,
                final_score DOUBLE NOT NULL,
                veto_triggered BOOLEAN NOT NULL,
                veto_reason VARCHAR,
                payload_json TEXT NOT NULL,
                prev_hash VARCHAR NOT NULL,
                docket_hash VARCHAR NOT NULL
            )
        """)

    def record(self, passed: bool, final_score: float, veto_triggered: bool, veto_reason: str, payload: Dict[str, Any]) -> str:
        last = self.conn.execute("SELECT seq, docket_hash FROM verdict_dockets ORDER BY seq DESC LIMIT 1").fetchone()
        next_seq = 1 if last is None else int(last[0]) + 1
        prev_hash = "GENESIS_0" * 8 if last is None else str(last[1])
        ts = datetime.now(timezone.utc).isoformat()
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        docket_hash = hashlib.sha256(f"{next_seq}|{ts}|{passed}|{final_score:.6f}|{veto_triggered}|{veto_reason}|{canonical}|{prev_hash}".encode("utf-8")).hexdigest()
        self.conn.execute(
            "INSERT INTO verdict_dockets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [next_seq, ts, passed, final_score, veto_triggered, veto_reason, canonical, prev_hash, docket_hash],
        )
        return docket_hash

    @staticmethod
    def to_otel_attributes(docket_hash: str, passed: bool, final_score: float, escalation_tier: str, veto_reason: str = "") -> Dict[str, Any]:
        return {
            "gen_ai.evaluation.name": "rag_tribunal.tribunal",
            "gen_ai.evaluation.score.value": final_score,
            "gen_ai.evaluation.score.label": "pass" if passed else "veto",
            "gen_ai.evaluation.explanation": veto_reason or "Verified against retrieved context.",
            "verdict.escalation_tier": escalation_tier,
            "verdict.docket_hash": docket_hash,
        }

    def verify_chain(self) -> bool:
        rows = self.conn.execute("SELECT seq, timestamp_utc, passed, final_score, veto_triggered, veto_reason, payload_json, prev_hash, docket_hash FROM verdict_dockets ORDER BY seq ASC").fetchall()
        expected_prev = "GENESIS_0" * 8
        for seq, ts, passed, score, veto, v_reason, payload_json, prev_hash, docket_hash in rows:
            if prev_hash != expected_prev:
                return False
            recomputed = hashlib.sha256(f"{seq}|{ts}|{passed}|{score:.6f}|{veto}|{v_reason}|{payload_json}|{prev_hash}".encode("utf-8")).hexdigest()
            if recomputed != docket_hash:
                return False
            expected_prev = docket_hash
        return True

    def close(self) -> None:
        self.conn.close()