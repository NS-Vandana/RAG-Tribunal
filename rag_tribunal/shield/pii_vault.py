"""Pre-LLM reversible PII tokenization vault with salted SHA-256 audit metadata."""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from typing import Iterable, List, Tuple


@dataclass(frozen=True)
class PIIAuditRecord:
    """Zero-raw-PII audit summary safe for structured logs and docket ledgers."""

    token_count: int
    categories: List[str] = field(default_factory=list)
    input_sha256: str = ""


class LocalPIIVault:
    """Per-request, in-memory reversible tokenizer for sensitive identifiers."""

    # Ordered from most specific to broadest so patterns don't partially overlap.
    _PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
        ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")),
        ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
        ("EMIRATES_ID", re.compile(r"\b784[- ]?\d{4}[- ]?\d{7}[- ]?\d\b")),
        ("UAE_TRN", re.compile(r"\b100\d{12}\b")),
        ("IN_PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
        ("IN_AADHAAR", re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b")),
        ("PHONE", re.compile(r"(?:\+\d{1,3}[\s-]?)?\b\d{7,15}\b")),
    ]

    def __init__(self, salt: bytes | None = None) -> None:
        self._salt: bytes = salt if salt is not None else os.urandom(16)
        self._token_to_raw: dict[str, str] = {}
        self._raw_to_token: dict[str, str] = {}
        self._counters: dict[str, int] = {}

    def _next_token(self, category: str, raw_value: str) -> str:
        if raw_value in self._raw_to_token:
            return self._raw_to_token[raw_value]
        idx = self._counters.get(category, 0) + 1
        self._counters[category] = idx
        token = f"[{category}_{idx}]"
        self._raw_to_token[raw_value] = token
        self._token_to_raw[token] = raw_value
        return token

    def tokenize(
        self,
        text: str,
        custom_entities: Iterable[str] | None = None,
    ) -> Tuple[str, PIIAuditRecord]:
        """Replace detected PII and custom entities with reversible placeholders."""
        input_sha256 = hashlib.sha256(self._salt + text.encode("utf-8")).hexdigest()
        sanitized = text
        categories_seen: set[str] = set()

        # 1. Mask caller-supplied custom entity names (longest first to avoid partial hits).
        if custom_entities:
            cleaned = sorted(
                {e.strip() for e in custom_entities if e and e.strip()},
                key=len,
                reverse=True,
            )
            for entity in cleaned:
                pattern = re.compile(re.escape(entity), re.IGNORECASE)
                def _sub_entity(match: re.Match[str]) -> str:
                    categories_seen.add("ENTITY")
                    return self._next_token("ENTITY", match.group(0))
                sanitized = pattern.sub(_sub_entity, sanitized)

        # 2. Mask structured identifier patterns.
        for category, pattern in self._PATTERNS:
            def _sub_pattern(match: re.Match[str], cat: str = category) -> str:
                categories_seen.add(cat)
                return self._next_token(cat, match.group(0))
            sanitized = pattern.sub(_sub_pattern, sanitized)

        audit = PIIAuditRecord(
            token_count=len(self._token_to_raw),
            categories=sorted(categories_seen),
            input_sha256=input_sha256,
        )
        return sanitized, audit

    def detokenize(self, text: str, allow_reveal: bool = False) -> str:
        """Restore original values only when allow_reveal=True."""
        if not allow_reveal:
            return text
        restored = text
        for token, raw_value in self._token_to_raw.items():
            restored = restored.replace(token, raw_value)
        return restored