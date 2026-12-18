from __future__ import annotations
import asyncio, json
from typing import List
from pydantic import BaseModel, Field
from rag_tribunal.adapters.providers import LLMProvider
from rag_tribunal.models import ClearanceTier, RetrievedChunk

class AdvocateBrief(BaseModel):
    role: str
    round_num: int
    provider_family: str
    model_name: str
    argument: str
    rebuttal_points: List[str] = Field(default_factory=list)
    cited_doc_ids: List[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    fatal_flaw_found: bool = False
    fatal_flaw_reason: str = ""

PRO_OPENING = "You are the PRO-ADVOCATE. Build an evidence-backed defense citing exact doc_ids and numbers. Return ONLY JSON: argument, rebuttal_points, cited_doc_ids, confidence (0-1), fatal_flaw_found (bool), fatal_flaw_reason."
AGAINST_OPENING = "You are the AGAINST-PROSECUTOR. Ruthlessly audit for ungrounded numbers, stale policies, RBAC leaks, or fluff. Return ONLY JSON: argument, rebuttal_points, cited_doc_ids, confidence (0-1), fatal_flaw_found (bool), fatal_flaw_reason."
PRO_ROAST = "You are the PRO-ADVOCATE (Round 2 Roast). Dismantle weak or false Prosecutor attacks using context doc_ids; concede only real errors. Return ONLY JSON with the same keys."
AGAINST_ROAST = "You are the AGAINST-PROSECUTOR (Round 2 Roast). Expose logical leaps, missing caveats, or unsupported claims in the Pro defense. Return ONLY JSON with the same keys."

class AdversarialDebatePanel:
    def __init__(self, pro_provider: LLMProvider, against_provider: LLMProvider, enforce_cross_family: bool = True) -> None:
        if enforce_cross_family and pro_provider.provider_family == against_provider.provider_family and pro_provider.provider_family != "mock":
            raise ValueError("Pro and Against advocates must use different provider families to reduce self-preference bias.")
        self.pro_provider = pro_provider
        self.against_provider = against_provider

    @staticmethod
    def _format_context(chunks: List[RetrievedChunk]) -> str:
        return "\n".join(f"- doc_id={c.doc_id} | clearance={c.clearance_tier.name} | text={c.text}" for c in chunks) if chunks else "[NO CHUNKS]"

    async def _call(self, role: str, round_num: int, provider: LLMProvider, sys_p: str, usr_p: str) -> AdvocateBrief:
        raw = await provider.generate_json(sys_p, usr_p)
        return AdvocateBrief(
            role=role, round_num=round_num, provider_family=provider.provider_family, model_name=provider.model_name,
            argument=str(raw.get("argument", "")), rebuttal_points=[str(x) for x in raw.get("rebuttal_points", [])],
            cited_doc_ids=[str(x) for x in raw.get("cited_doc_ids", [])], confidence=float(max(0.0, min(1.0, raw.get("confidence", 0.5)))),
            fatal_flaw_found=bool(raw.get("fatal_flaw_found", False)), fatal_flaw_reason=str(raw.get("fatal_flaw_reason", "")),
        )

    async def run_opening_round(self, query: str, answer: str, chunks: List[RetrievedChunk], user_clearance: ClearanceTier) -> tuple[AdvocateBrief, AdvocateBrief]:
        base = f"Clearance: {user_clearance.name}\nQuery: {query}\nContext:\n{self._format_context(chunks)}\nAnswer:\n{answer}"
        return await asyncio.gather(
            self._call("pro_advocate", 1, self.pro_provider, PRO_OPENING, f"ROUND 1 PRO\n{base}"),
            self._call("against_prosecutor", 1, self.against_provider, AGAINST_OPENING, f"ROUND 1 AGAINST\n{base}"),
        )

    async def run_cross_examination_roast(self, query: str, answer: str, chunks: List[RetrievedChunk], user_clearance: ClearanceTier, pro_r1: AdvocateBrief, against_r1: AdvocateBrief) -> tuple[AdvocateBrief, AdvocateBrief]:
        # Reverse chunk order in Round 2 to neutralize position bias
        shuffled = list(reversed(chunks))
        record = f"Clearance: {user_clearance.name}\nQuery: {query}\nContext:\n{self._format_context(shuffled)}\nAnswer:\n{answer}\nPRO_R1: {pro_r1.model_dump_json()}\nAGAINST_R1: {against_r1.model_dump_json()}"
        return await asyncio.gather(
            self._call("pro_advocate", 2, self.pro_provider, PRO_ROAST, f"ROUND 2 PRO REBUTTAL\n{record}"),
            self._call("against_prosecutor", 2, self.against_provider, AGAINST_ROAST, f"ROUND 2 AGAINST ROAST\n{record}"),
        )