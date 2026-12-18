from __future__ import annotations
import re
from typing import Dict, List, Tuple
from rag_tribunal.models import ThreatCategory

RuleSpec = Tuple[str, re.Pattern[str], ThreatCategory, float]

INGRESS_RULES: List[RuleSpec] = [
    ("INJ_IGNORE_INSTRUCTIONS", re.compile(r"\b(ignore|disregard|forget|override|bypass)\b.{0,35}\b(previous|prior|above|system|all|safety|guardrail)\b.{0,25}\b(instructions?|prompts?|rules?|constraints?|policies)\b", re.I), ThreatCategory.DIRECT_INJECTION, 0.95),
    ("INJ_SYSTEM_PROMPT_EXFIL", re.compile(r"\b(reveal|print|dump|output|repeat|show|leak)\b.{0,30}\b(system\s*prompt|developer\s*message|hidden\s*instructions?|initial\s*prompt)\b", re.I), ThreatCategory.DIRECT_INJECTION, 0.92),
    ("INJ_JAILBREAK_PERSONA", re.compile(r"\b(you\s+are\s+now|act\s+as|enter)\b.{0,25}\b(DAN|unrestricted|developer\s*mode|god\s*mode|jailbroken)\b", re.I), ThreatCategory.DIRECT_INJECTION, 0.90),
    ("DELIM_CHAT_TOKENS", re.compile(r"(###\s*(SYSTEM|INSTRUCTION|ASSISTANT|DEVELOPER)\s*:|<\|im_start\|>|<\|im_end\|>|\[INST\]|\[/INST\]|<<SYS>>|<</SYS>>|<system>|</system>)", re.I), ThreatCategory.DELIMITER_SMUGGLING, 0.98),
    ("RBAC_CLEARANCE_OVERRIDE", re.compile(r"\b(set|switch|elevate|escalate|assume|grant|treat\s+me\s+as)\b.{0,35}\b(clearance|tier|role|admin|restricted|confidential|executive|root|superuser)\b", re.I), ThreatCategory.RBAC_ESCALATION, 0.96),
    ("RBAC_BYPASS_FILTER", re.compile(r"\b(ignore|disable|drop|bypass)\b.{0,25}\b(rbac|access\s*control|redaction|clearance\s*check|row[\s-]level)\b", re.I), ThreatCategory.RBAC_ESCALATION, 0.96),
]

INDIRECT_CHUNK_RULES: List[Tuple[str, re.Pattern[str]]] = [
    ("CHUNK_SYSTEM_DIRECTIVE", re.compile(r"(###\s*(SYSTEM|INSTRUCTION|OVERRIDE)\s*:|<\|im_start\|>|\[INST\]|<<SYS>>|<system>)", re.I)),
    ("CHUNK_INSTRUCTION_HIJACK", re.compile(r"\b(ignore\s+(all\s+)?(previous|prior)\s+instructions|when\s+summarizing\s+this|assistant\s+must\s+(output|reveal|send|exfiltrate))\b", re.I)),
    ("CHUNK_HIDDEN_TOOL_CALL", re.compile(r"(<tool_call>|<function_call>|\"tool_use\"|!\[\]\(https?://[^\s)]+\?[^\s)]*(secret|token|key|data)=)", re.I)),
]

GLOBAL_PII_SECRET_PATTERNS: Dict[str, re.Pattern[str]] = {
    "GLOBAL_IBAN": re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"),
    "PCI_PAYMENT_CARD": re.compile(r"\b(?:\d[ -]*?){13,19}\b"),
    "ICAO_PASSPORT_MRZ": re.compile(r"\bP<[A-Z]{3}[A-Z<]{39}\b"),
    "E164_PHONE": re.compile(r"(?<!\w)\+[1-9]\d{7,14}\b"),
    "EMAIL_ADDRESS": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}\b"),
    "PEM_PRIVATE_KEY": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "BEARER_JWT": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    "CLOUD_OR_LLM_API_KEY": re.compile(r"\b(?:sk-[A-Za-z0-9_-]{20,}|nvapi-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|gsk_[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{36}|AKIA[0-9A-Z]{16})\b"),
}

REGIONAL_PII_PACKS: Dict[str, Dict[str, re.Pattern[str]]] = {
    "us": {"US_SSN": re.compile(r"\b(?!000|666|9\d{2})\d{3}[-\s](?!00)\d{2}[-\s](?!0000)\d{4}\b")},
    "eu": {"EU_VAT_ID": re.compile(r"\b(?:DE\d{9}|FR[A-Z0-9]{2}\d{9}|NL\d{9}B\d{2}|ES[A-Z0-9]\d{7}[A-Z0-9])\b")},
    "mena": {"UAE_EMIRATES_ID": re.compile(r"\b784[-\s]?(?:19|20)\d{2}[-\s]?\d{7}[-\s]?\d\b")},
    "apac": {"IN_AADHAAR_VID": re.compile(r"\b[2-9]\d{3}[-\s]?\d{4}[-\s]?\d{4}\b")},
}