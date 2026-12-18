from __future__ import annotations
from rag_tribunal.cache.rbac_cache import RBACSemanticCache
from rag_tribunal.models import ClearanceTier

def test_l1_exact_and_multi_tenant_acl_isolation() -> None:
    cache = RBACSemanticCache(":memory:", similarity_threshold=0.85)
    cache.put("What is the Q4 budget?", "Budget is $42M.", ClearanceTier.CONFIDENTIAL, ["ma-2026"], tenant_id="acme", acl_roles=["finance"])
    assert cache.lookup("What is the Q4 budget?", ClearanceTier.PUBLIC, tenant_id="acme", acl_roles=["finance"]) is None
    assert cache.lookup("What is the Q4 budget?", ClearanceTier.CONFIDENTIAL, tenant_id="beta", acl_roles=["finance"]) is None
    assert cache.lookup("What is the Q4 budget?", ClearanceTier.CONFIDENTIAL, tenant_id="acme", acl_roles=["hr"]) is None
    hit = cache.lookup("What is the Q4 budget?", ClearanceTier.CONFIDENTIAL, tenant_id="acme", acl_roles=["finance"])
    assert hit is not None and hit.layer == "L1_EXACT" and hit.similarity == 1.0
    cache.close()

def test_supersession_invalidation_purges_stale_entries() -> None:
    cache = RBACSemanticCache(":memory:", similarity_threshold=0.85)
    cache.put("Travel per diem rate?", "$75/day under Policy v1.", ClearanceTier.INTERNAL, ["travel-v1"])
    cache.put("Laptop refresh cycle?", "Every 36 months.", ClearanceTier.INTERNAL, ["it-hw-v1"])
    assert cache.invalidate_by_doc_ids(["travel-v1"]) == 1
    assert cache.lookup("Travel per diem rate?", ClearanceTier.INTERNAL) is None
    assert cache.lookup("Laptop refresh cycle?", ClearanceTier.INTERNAL) is not None
    cache.close()