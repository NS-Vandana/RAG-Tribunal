# RAG-Verdict (v1.0.0)

Standalone, model-agnostic **AI governance control plane** for RAG systems: Attack Shield, hybrid L1/L2 multi-tenant RBAC semantic cache, and a calibrated adversarial courtroom tribunal.

Zero C++/ONNX build dependencies. Runs offline in CI with deterministic mocks or live across Google Gemini, NVIDIA NIM, OpenRouter, and Groq.

## Three Core Pillars

1. **Attack Shield (`rag_verdict/shield/`)**
   - Ingress: Blocks direct prompt injection, delimiter smuggling, RBAC escalation, and Base64/Hex/Unicode obfuscated payloads.
   - Context Sanitizer: Quarantines poisoned retrieved chunks and strips content above the caller's clearance tier.
   - Egress: Global PII & secret redaction (ISO IBAN Mod-97, PCI-DSS Luhn, ICAO MRZ, E.164, PEM/JWT/API keys) with opt-in regional packs (`us`, `eu`, `mena`, `apac`) and higher-clearance numeric leak blocking.

2. **Hybrid L1 + L2 RBAC Semantic Cache (`rag_verdict/cache/`)**
   - **L1 Exact-Match:** SHA-256 hash lookup ahead of vector search for repeat queries.
   - **L2 Semantic:** Cosine similarity strictly scoped by `(tenant_id, acl_scope_hash, clearance_tier)`.
   - **Freshness Hook:** `invalidate_by_doc_ids()` purges stale cached answers when source documents are superseded.

3. **Adversarial Multi-Agent Tribunal (`rag_verdict/tribunal/`)**
   - Cross-family **Pro-Advocate vs. Against-Prosecutor** opening briefs and Round 2 cross-examination roast with chunk-order shuffling.
   - Deterministic pre-judge citation & numeric verification gate (`evidence_verifier.py`).
   - 3-tier adaptive escalation: `FAST_GATE` (0 LLM calls), `STANDARD_DEBATE`, and `FULL_ROAST`.
   - Tamper-evident SHA-256 hash-chained DuckDB ledger (`docket_ledger.py`) with OpenTelemetry-compatible `gen_ai.evaluation.*` attributes.

## Production System Boundary (8-Layer Map)

- **Owned by RAG-Verdict (Control Plane):** Answer quality (grounding, citations, fallback), observability & evals (latency, quality, hallucinations, OTel attributes), and safety operations (ACLs, PII, prompt injection, L1/L2 caching).
- **Integrated via Hooks:** Online query wrapping (`client.py` + OpenAI-compatible `/v1/chat/completions` proxy), freshness invalidation (`invalidate_by_doc_ids()`), and persistent DuckDB state.
- **Upstream Pipeline Responsibility:** Offline ingestion/chunking/embedding and hybrid retrieval/reranking (e.g., `Enterprise-RAG-Chatbot`, LlamaIndex, LangChain).

## Measured Local Telemetry (Offline Sanity Run, Python 3.10.5)

- Ingress Shield block latency: **0.153 ms**
- L1 Exact-Match cache hit latency: **3.826 ms**
- Cross-tier cache leakage: **0.0%**
- Deterministic `FAST_GATE` avg latency: **18.52 ms**
- Calibration sanity check (`4` synthetic cases): `cohens_kappa = 1.0`, `accuracy = 1.0`

## Quickstart

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -e ".[dev]"
    ruff check rag_verdict tests
    pytest -v
    python -m rag_verdict.benchmarks.run_calibration

## Run FastAPI Sidecar & OpenAI-Compatible Proxy

    uvicorn rag_verdict.api.sidecar:app --host 127.0.0.1 --port 8090

## Roadmap (v2.0.0)

- Human-in-the-loop feedback store & few-shot judge calibration loop
- Multi-step agent trajectory evaluation, loop detection & token budgets
- 100-case labeled golden calibration benchmark (`Cohen's kappa >= 0.75`)