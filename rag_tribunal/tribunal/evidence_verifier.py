from __future__ import annotations
import re
from typing import List
from pydantic import BaseModel
from rag_tribunal.models import RetrievedChunk

class CitationAuditResult(BaseModel):
    valid_citations: List[str]
    fabricated_citations: List[str]
    unverified_numbers_in_answer: List[str]
    integrity_score: float

_NUM_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?%?\b")

def audit_citations_and_numbers(answer: str, cited_doc_ids: List[str], chunks: List[RetrievedChunk]) -> CitationAuditResult:
    chunk_map = {c.doc_id: c.text for c in chunks}
    valid_docs = [d for d in cited_doc_ids if d in chunk_map]
    fake_docs = [d for d in cited_doc_ids if d not in chunk_map]
    context_nums = {m.group(0).replace(",", "") for m in _NUM_RE.finditer("\n".join(c.text for c in chunks))}
    answer_nums = {
        m.group(0).replace(",", "")
        for m in _NUM_RE.finditer(answer)
        if len(m.group(0).replace(",", "").rstrip("%").replace(".", "")) >= 2 or "." in m.group(0) or m.group(0).endswith("%")
    }
    unverified = sorted(answer_nums - context_nums)
    integrity = round(max(0.0, 1.0 - (0.35 * len(fake_docs)) - (0.25 * len(unverified))), 4)
    return CitationAuditResult(valid_citations=valid_docs, fabricated_citations=fake_docs, unverified_numbers_in_answer=unverified, integrity_score=integrity)