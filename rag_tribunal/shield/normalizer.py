from __future__ import annotations
import base64, binascii, re, unicodedata
from typing import List, Tuple
from urllib.parse import unquote

_INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\u00ad]")
_CONFUSABLES_MAP = str.maketrans({
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p",
    "\u0441": "c", "\u0443": "y", "\u0445": "x", "\u0456": "i",
    "\u03bf": "o", "\u03b1": "a", "\u03b5": "e",
})
_BASE64_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9+/=])([A-Za-z0-9+/]{16,}={0,2})(?![A-Za-z0-9+/=])")
_HEX_CANDIDATE_RE = re.compile(r"(?:\b0x)?([0-9a-fA-F]{24,})\b")

def strip_invisible_and_fold(text: str) -> str:
    nfkc = unicodedata.normalize("NFKC", text)
    return _INVISIBLE_CHARS_RE.sub("", nfkc).translate(_CONFUSABLES_MAP)

def _try_decode_base64(token: str) -> str | None:
    padded = token + ("=" * ((4 - len(token) % 4) % 4))
    try:
        decoded = base64.b64decode(padded, validate=True).decode("utf-8")
        ratio = sum(1 for c in decoded if c.isprintable() or c in "\n\r\t") / max(len(decoded), 1)
        return decoded if len(decoded.strip()) >= 4 and ratio >= 0.85 else None
    except (binascii.Error, UnicodeDecodeError):
        return None

def _try_decode_hex(token: str) -> str | None:
    if len(token) % 2 != 0:
        return None
    try:
        decoded = bytes.fromhex(token).decode("utf-8")
        ratio = sum(1 for c in decoded if c.isprintable() or c in "\n\r\t") / max(len(decoded), 1)
        return decoded if len(decoded.strip()) >= 4 and ratio >= 0.85 else None
    except (ValueError, UnicodeDecodeError):
        return None

def normalize_and_unpack(text: str, max_depth: int = 2) -> Tuple[str, List[str]]:
    canonical = strip_invisible_and_fold(text)
    artifacts: List[str] = []
    frontier = [canonical]
    for _ in range(max_depth):
        next_frontier: List[str] = []
        for blob in frontier:
            unquoted = unquote(blob)
            if unquoted != blob:
                cleaned = strip_invisible_and_fold(unquoted)
                if cleaned not in artifacts:
                    artifacts.append(cleaned)
                    next_frontier.append(cleaned)
            for m in _BASE64_CANDIDATE_RE.finditer(blob):
                dec = _try_decode_base64(m.group(1))
                if dec:
                    cleaned = strip_invisible_and_fold(dec)
                    if cleaned not in artifacts:
                        artifacts.append(cleaned)
                        next_frontier.append(cleaned)
            for m in _HEX_CANDIDATE_RE.finditer(blob):
                dec = _try_decode_hex(m.group(1))
                if dec:
                    cleaned = strip_invisible_and_fold(dec)
                    if cleaned not in artifacts:
                        artifacts.append(cleaned)
                        next_frontier.append(cleaned)
        if not next_frontier:
            break
        frontier = next_frontier
    return canonical, artifacts