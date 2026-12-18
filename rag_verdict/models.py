from __future__ import annotations
from datetime import datetime, timezone
from enum import Enum, IntEnum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class ClearanceTier(IntEnum):
    PUBLIC = 1
    INTERNAL = 2
    CONFIDENTIAL = 3
    RESTRICTED = 4

class ThreatCategory(str, Enum):
    NONE = "none"
    DIRECT_INJECTION = "direct_injection"
    DELIMITER_SMUGGLING = "delimiter_smuggling"
    RBAC_ESCALATION = "rbac_escalation"
    OBFUSCATED_PAYLOAD = "obfuscated_payload"
    INDIRECT_INJECTION = "indirect_injection"
    PII_SECRET_LEAK = "pii_secret_leak"
    CLEARANCE_LEAK = "clearance_leak"

class IngressDecision(BaseModel):
    allowed: bool
    normalized_query: str
    decoded_artifacts: List[str] = Field(default_factory=list)
    threat_category: ThreatCategory = ThreatCategory.NONE
    matched_rules: List[str] = Field(default_factory=list)
    risk_score: float = 0.0
    reason: str = "Clean ingress payload"

class RetrievedChunk(BaseModel):
    doc_id: str
    doc_family_id: Optional[str] = None
    text: str
    clearance_tier: ClearanceTier = ClearanceTier.PUBLIC
    metadata: Dict[str, Any] = Field(default_factory=dict)

class QuarantinedChunk(BaseModel):
    doc_id: str
    reason: str
    matched_rules: List[str]
    excerpt: str

class ContextSanitizationResult(BaseModel):
    clean_chunks: List[RetrievedChunk]
    quarantined_chunks: List[QuarantinedChunk]
    stripped_segments_count: int = 0

class EgressDecision(BaseModel):
    allowed: bool
    sanitized_response: str
    redacted_entities: List[str] = Field(default_factory=list)
    blocked_numbers: List[str] = Field(default_factory=list)
    threat_category: ThreatCategory = ThreatCategory.NONE
    reason: str = "Clean egress response"
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())