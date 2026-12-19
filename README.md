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
    A[Client / Agent Request] --> B[Attack Shield & AgentCard Gate]
    B --> C[Policy-as-Code Lattice<br/>ALLOW < MASK < ESCALATE < DENY]
    C -->|Gray Area / High Risk| D[4-Advocate Parallel Tribunal<br/>Blind R1 + Cited R2]
    D --> E[Order-Swapped Presiding Judge]
    E -->|Fail-Safe / Budget Cap| F[ESCALATE_TO_HUMAN_COUNSEL]
    C & E & F --> G[SHA-256 Audit Ledger<br/>Docket Replay & Factsheet]
