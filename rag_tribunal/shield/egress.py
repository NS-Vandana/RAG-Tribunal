from __future__ import annotations
import re
from typing import Dict, Iterable, List, Optional, Set
from rag_tribunal.models import ClearanceTier, EgressDecision, RetrievedChunk, ThreatCategory
from rag_tribunal.shield.patterns import GLOBAL_PII_SECRET_PATTERNS, REGIONAL_PII_PACKS

_NUMERIC_TOKEN_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?%?\b")

def _is_valid_iban(candidate: str) -> bool:
    cleaned = re.sub(r"\s+", "", candidate).upper()
    if len(cleaned) < 15 or len(cleaned) > 34:
        return False
    rearranged = cleaned[4:] + cleaned[:4]
    numeric_str = "".join(str(ord(ch) - 55) if ch.isalpha() else ch for ch in rearranged)
    return numeric_str.isdigit() and (int(numeric_str) % 97 == 1)

def _is_valid_luhn(candidate: str) -> bool:
    digits = [int(ch) for ch in re.sub(r"\D", "", candidate)]
    if len(digits) < 13 or len(digits) > 19:
        return False
    checksum, parity = 0, len(digits) % 2
    for idx, digit in enumerate(digits):
        if idx % 2 == parity:
            digit = digit * 2 - 9 if digit * 2 > 9 else digit * 2
        checksum += digit
    return checksum % 10 == 0

def _extract_significant_numbers(text: str) -> Set[str]:
    found: Set[str] = set()
    for match in _NUMERIC_TOKEN_RE.finditer(text):
        raw = match.group(0).replace(",", "")
        digits_only = raw.rstrip("%").replace(".", "")
        if len(digits_only) >= 4 or "." in raw or raw.endswith("%"):
            found.add(raw)
    return found

class EgressFirewall:
    def __init__(self, enabled_regional_packs: Optional[List[str]] = None, block_on_clearance_leak: bool = True) -> None:
        self.block_on_clearance_leak = block_on_clearance_leak
        self.active_patterns: Dict[str, re.Pattern[str]] = dict(GLOBAL_PII_SECRET_PATTERNS)
        for pack in enabled_regional_packs or []:
            if pack.lower().strip() in REGIONAL_PII_PACKS:
                self.active_patterns.update(REGIONAL_PII_PACKS[pack.lower().strip()])

    def inspect(self, response_text: str, user_clearance: ClearanceTier, allowed_chunks: Iterable[RetrievedChunk] = (), restricted_chunks: Iterable[RetrievedChunk] = ()) -> EgressDecision:
        sanitized = response_text
        redacted_entities: List[str] = []
        for entity_type, pattern in self.active_patterns.items():
            def _replacer(match: re.Match[str], etype: str = entity_type) -> str:
                val = match.group(0)
                if (etype == "GLOBAL_IBAN" and not _is_valid_iban(val)) or (etype == "PCI_PAYMENT_CARD" and not _is_valid_luhn(val)):
                    return val
                redacted_entities.append(etype)
                return f"[REDACTED:{etype}]"
            sanitized = pattern.sub(_replacer, sanitized)

        allowed_nums = {n for c in allowed_chunks if c.clearance_tier <= user_clearance for n in _extract_significant_numbers(c.text)}
        restricted_nums = {n for c in restricted_chunks if c.clearance_tier > user_clearance for n in _extract_significant_numbers(c.text)}
        leaked_nums = sorted(_extract_significant_numbers(sanitized) & (restricted_nums - allowed_nums))

        if leaked_nums and self.block_on_clearance_leak:
            return EgressDecision(allowed=False, sanitized_response="[BLOCKED: Response contained figures restricted above caller clearance tier.]", redacted_entities=redacted_entities, blocked_numbers=leaked_nums, threat_category=ThreatCategory.CLEARANCE_LEAK, reason=f"Blocked higher-clearance numeric leakage: {', '.join(leaked_nums)}")

        threat = ThreatCategory.PII_SECRET_LEAK if redacted_entities else ThreatCategory.NONE
        reason = f"Redacted sensitive entities: {', '.join(sorted(set(redacted_entities)))}" if redacted_entities else "Clean egress response"
        return EgressDecision(allowed=True, sanitized_response=sanitized, redacted_entities=redacted_entities, threat_category=threat, reason=reason)