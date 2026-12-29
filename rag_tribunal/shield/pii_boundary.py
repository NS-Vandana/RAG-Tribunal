"""Inbound/outbound LocalPIIVault boundary helper for proxy and SDK pipelines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Set

from rag_tribunal.shield.pii_vault import LocalPIIVault, PIIAuditRecord

ALLOWED_REVEAL_ROLES: Set[str] = {"admin", "auditor", "authorized_reviewer"}


@dataclass(frozen=True)
class SanitizedEnvelope:
    """Carries tokenized text downstream plus zero-raw-PII audit metadata."""

    safe_prompt: str
    audit: PIIAuditRecord
    vault: LocalPIIVault

    def render_response(self, raw_response: str, actor_role: str) -> str:
        """Detokenize outbound text only for authorized roles."""
        return self.vault.detokenize(
            raw_response,
            allow_reveal=(actor_role.lower() in ALLOWED_REVEAL_ROLES),
        )


def apply_inbound_pii_boundary(
    prompt: str,
    custom_entities: Iterable[str] | None = None,
) -> SanitizedEnvelope:
    """Instantiate a fresh per-request vault and tokenize before shield/LLM calls."""
    vault = LocalPIIVault()
    safe_prompt, audit = vault.tokenize(prompt, custom_entities=custom_entities)
    return SanitizedEnvelope(safe_prompt=safe_prompt, audit=audit, vault=vault)