from __future__ import annotations
import hashlib, json, re, uuid
from datetime import datetime, timezone
from typing import Callable, List, Optional
import duckdb, numpy as np
from pydantic import BaseModel, Field
from rag_tribunal.models import ClearanceTier

_TOKEN_RE = re.compile(r"[a-z0-9]+")

def _compute_acl_hash(acl_roles: Optional[List[str]]) -> str:
    norm = sorted({r.strip().lower() for r in (acl_roles or []) if r.strip()})
    return hashlib.sha256("|".join(norm).encode("utf-8")).hexdigest()[:16] if norm else "default_acl"

def _compute_exact_key(tenant_id: str, acl_hash: str, clearance: ClearanceTier, query: str) -> str:
    norm_q = " ".join(query.lower().strip().split())
    raw = f"{tenant_id.strip().lower()}|{acl_hash}|{int(clearance)}|{norm_q}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def default_deterministic_embedder(text: str, dim: int = 256) -> List[float]:
    vec = np.zeros(dim, dtype=np.float32)
    tokens = _TOKEN_RE.findall(text.lower().strip())
    features = list(tokens)
    for tok in tokens:
        if len(tok) >= 3:
            features.extend(tok[i : i + 3] for i in range(len(tok) - 2))
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        vec[idx] += 1.0 if (digest[4] & 1) == 0 else -1.0
    norm = float(np.linalg.norm(vec))
    if norm > 0.0:
        vec /= norm
    return vec.tolist()

class CacheEntry(BaseModel):
    cache_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    exact_key: str
    tenant_id: str = "default"
    acl_scope_hash: str = "default_acl"
    query: str
    response_text: str
    clearance_tier: ClearanceTier
    source_doc_ids: List[str] = Field(default_factory=list)
    verdict_docket_hash: Optional[str] = None
    created_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class CacheHit(BaseModel):
    entry: CacheEntry
    similarity: float
    layer: str  # "L1_EXACT" | "L2_SEMANTIC"

class RBACSemanticCache:
    def __init__(self, db_path: str = ":memory:", similarity_threshold: float = 0.93, embed_fn: Optional[Callable[[str], List[float]]] = None) -> None:
        self.db_path = db_path
        self.similarity_threshold = similarity_threshold
        self.embed_fn = embed_fn or default_deterministic_embedder
        self.conn = duckdb.connect(database=self.db_path)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS semantic_cache (
                cache_id VARCHAR PRIMARY KEY,
                exact_key VARCHAR NOT NULL,
                tenant_id VARCHAR NOT NULL,
                acl_scope_hash VARCHAR NOT NULL,
                clearance_tier INTEGER NOT NULL,
                query TEXT NOT NULL,
                response_text TEXT NOT NULL,
                embedding_json TEXT NOT NULL,
                source_doc_ids_json TEXT NOT NULL,
                verdict_docket_hash VARCHAR,
                created_at_utc VARCHAR NOT NULL
            )
        """)

    @staticmethod
    def _cosine_similarity(a: List[float], b: List[float]) -> float:
        va, vb = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
        denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
        return float(np.dot(va, vb) / denom) if denom > 0.0 else 0.0

    def put(self, query: str, response_text: str, clearance_tier: ClearanceTier, source_doc_ids: List[str], tenant_id: str = "default", acl_roles: Optional[List[str]] = None, verdict_docket_hash: Optional[str] = None) -> CacheEntry:
        t_id = tenant_id.strip().lower()
        acl_hash = _compute_acl_hash(acl_roles)
        exact_key = _compute_exact_key(t_id, acl_hash, clearance_tier, query)
        entry = CacheEntry(
            exact_key=exact_key,
            tenant_id=t_id,
            acl_scope_hash=acl_hash,
            query=query,
            response_text=response_text,
            clearance_tier=clearance_tier,
            source_doc_ids=sorted(set(source_doc_ids)),
            verdict_docket_hash=verdict_docket_hash,
        )
        self.conn.execute(
            "INSERT INTO semantic_cache VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [entry.cache_id, entry.exact_key, entry.tenant_id, entry.acl_scope_hash, int(entry.clearance_tier), entry.query, entry.response_text, json.dumps(self.embed_fn(query)), json.dumps(entry.source_doc_ids), entry.verdict_docket_hash, entry.created_at_utc],
        )
        return entry

    def lookup(self, query: str, user_clearance: ClearanceTier, tenant_id: str = "default", acl_roles: Optional[List[str]] = None) -> Optional[CacheHit]:
        t_id = tenant_id.strip().lower()
        acl_hash = _compute_acl_hash(acl_roles)
        exact_key = _compute_exact_key(t_id, acl_hash, user_clearance, query)

        # L1 Exact-Match Lookup (fastest path, zero vector compute)
        exact_row = self.conn.execute(
            "SELECT * FROM semantic_cache WHERE exact_key = ? LIMIT 1",
            [exact_key],
        ).fetchone()
        if exact_row:
            return CacheHit(
                entry=CacheEntry(
                    cache_id=exact_row[0], exact_key=exact_row[1], tenant_id=exact_row[2],
                    acl_scope_hash=exact_row[3], clearance_tier=ClearanceTier(exact_row[4]),
                    query=exact_row[5], response_text=exact_row[6],
                    source_doc_ids=json.loads(exact_row[8]), verdict_docket_hash=exact_row[9],
                    created_at_utc=exact_row[10],
                ),
                similarity=1.0,
                layer="L1_EXACT",
            )

        # L2 Semantic Similarity Lookup (scoped strictly by tenant + ACL + clearance)
        query_emb = self.embed_fn(query)
        rows = self.conn.execute(
            "SELECT * FROM semantic_cache WHERE tenant_id = ? AND acl_scope_hash = ? AND clearance_tier = ?",
            [t_id, acl_hash, int(user_clearance)],
        ).fetchall()
        best: Optional[CacheHit] = None
        for r in rows:
            sim = self._cosine_similarity(query_emb, json.loads(r[7]))
            if sim >= self.similarity_threshold and (best is None or sim > best.similarity):
                best = CacheHit(
                    entry=CacheEntry(
                        cache_id=r[0], exact_key=r[1], tenant_id=r[2],
                        acl_scope_hash=r[3], clearance_tier=ClearanceTier(r[4]),
                        query=r[5], response_text=r[6],
                        source_doc_ids=json.loads(r[8]), verdict_docket_hash=r[9],
                        created_at_utc=r[10],
                    ),
                    similarity=round(sim, 4),
                    layer="L2_SEMANTIC",
                )
        return best

    def invalidate_by_doc_ids(self, doc_ids: List[str]) -> int:
        targets = set(doc_ids)
        if not targets:
            return 0
        rows = self.conn.execute("SELECT cache_id, source_doc_ids_json FROM semantic_cache").fetchall()
        to_delete = [cid for cid, djson in rows if set(json.loads(djson)) & targets]
        if not to_delete:
            return 0
        placeholders = ", ".join(["?"] * len(to_delete))
        self.conn.execute(f"DELETE FROM semantic_cache WHERE cache_id IN ({placeholders})", to_delete)
        return len(to_delete)

    def invalidate_by_cache_id(self, cache_id: str) -> bool:
        if not self.conn.execute("SELECT 1 FROM semantic_cache WHERE cache_id = ?", [cache_id]).fetchone():
            return False
        self.conn.execute("DELETE FROM semantic_cache WHERE cache_id = ?", [cache_id])
        return True

    def close(self) -> None:
        self.conn.close()