# RAG-Tribunal

Standalone, model-agnostic **AI governance control plane** for enterprise RAG systems — combining security guardrails, access-scoped caching, policy-as-code enforcement, adversarial tribunal verification, and tamper-evident audit replay behind a single gateway.

---

## Release Overview

* **`v1.0.0` — Security & Grounding Core** *(formerly `RAG-Verdict`)*
  Attack shield, access-scoped L1/L2 RBAC semantic cache, adversarial grounding verification, and agent trajectory observability behind an OpenAI-compatible gateway.
* **`v2.0.0` — Governance Control Plane** *(Latest)*
  Adds a deterministic **Policy-as-Code lattice** (`ALLOW < MASK < ESCALATE < DENY`) with starter packs (`corporate_baseline`, `uae_pdpl_starter`, `eu_ai_act_logging`), a **4-advocate parallel tribunal** with order-swapped judge verification and fail-safe human escalation, a **50-case offline 3-way ablation benchmark**, and **SHA-256 hash-chained docket replay** aligned with EU AI Act logging and 6-month retention workflows.

---

## Architecture (`v2.0.0`)

```mermaid
flowchart LR
    A["Client or Agent Request"] --> B["Attack Shield & AgentCard Gate"]
    B --> C["Policy-as-Code Lattice (ALLOW to DENY)"]
    C -->|"Gray Area / High Risk"| D["4-Advocate Parallel Tribunal (Blind R1 + Cited R2)"]
    D --> E["Order-Swapped Presiding Judge"]
    E -->|"Fail-Safe / Budget Cap"| F["ESCALATE_TO_HUMAN_COUNSEL"]
    C --> G["SHA-256 Audit Ledger & Docket Replay"]
    E --> G
    F --> G
```

---

## Offline 3-Way Ablation Baseline

> *Note: Metrics below are produced by the deterministic offline CI regression simulation in `benchmarks/golden_suite.py` (not live LLM API calls).*

| Mode | Accuracy | Cohen's Kappa | FP Block Rate | Avg Latency (ms) | Est. $/1k Verdicts |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `single_judge` | 0.7 | 0.605 | 0.5 | 14.0 | $2.0 |
| `majority_vote` | 0.9 | 0.865 | 0.0 | 38.0 | $6.0 |
| `4_advocate_panel` | 1.0 | 1.0 | 0.0 | 82.0 | $18.0 |

---

## Quickstart

```bash
git clone https://github.com/NS-Vandana/RAG-Tribunal.git
cd RAG-Tribunal

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
python benchmarks/golden_suite.py
```

---

## License

MIT License — see [LICENSE](LICENSE) for details.

## Production Deployment Notes
When exposing RAG-Tribunal beyond a local sidecar:
- **Inbound PII Boundary:** Call pply_inbound_pii_boundary() before shield and LLM adapters; log only PIIAuditRecord (	oken_count, categories, input_sha256) and gate detokenize(..., allow_reveal=True) by server-side role (LLM02:2026).
- **Prompt Injection Defense:** Treat all retrieved chunks and tool outputs as untrusted data (LLM01:2026).
- **Upstream SSRF Allowlisting:** Restrict outbound proxy URLs to an explicit provider allowlist and block internal/metadata IP ranges.
- **API Auth & Rate Limiting:** Enforce server-side bearer token verification, CORS origin allowlists, and per-tenant rate/token limits (LLM06:2026).
- **Telemetry Privacy:** Keep OpenTelemetry GenAI content capture disabled by default; emit only metadata (gen_ai.client.operation.duration, gen_ai.client.token.usage, gen_ai.evaluation.*). See docs/sample_otel_trace.json.
