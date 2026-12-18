# RAG-Tribunal (v1.0.0)

Standalone, model-agnostic **AI governance control plane** for enterprise RAG systems — combining security guardrails, access-scoped caching, and adversarial grounding evaluation behind a single gateway.

Lightweight pure-Python runtime. Runs deterministically in CI or alongside any production LLM provider.

## Core Capabilities

- **Security Guardrails:** Screens ingress queries against prompt injection and escalation attempts, quarantines untrusted context, and redacts sensitive PII/secrets on egress.
- **Access-Scoped Caching:** Multi-tier caching partitioned by tenant, role, and clearance level, with event-driven invalidation for superseded documents.
- **Grounding Evaluation:** Multi-agent adversarial review paired with deterministic pre-judgment checks and adaptive escalation tiers to balance rigor and latency.
- **Audit & Observability:** Tamper-evident audit logging with OpenTelemetry-compatible telemetry attributes.

## Production System Boundary

- **Control Plane (RAG-Tribunal):** Grounding verification, safety enforcement, access-scoped caching, and audit telemetry.
- **Integration Layer:** Drop-in Python wrapper and OpenAI-compatible sidecar gateway.
- **Upstream Pipeline:** Ingestion, chunking, embedding, and retrieval remain decoupled in your existing RAG stack.

## Measured Local Telemetry (Offline Sanity Run)

- Ingress block latency: **0.153 ms**
- L1 cache hit latency: **3.826 ms**
- Cross-tier cache leakage: **0.0%**
- Deterministic fast-gate avg latency: **18.52 ms**
- Calibration sanity check (4 synthetic cases): `cohens_kappa = 1.0`, `accuracy = 1.0`

## Roadmap

- **`v2.0.0`:** Human-in-the-loop feedback calibration, expanded labeled golden benchmark, and optional agentic workflow governance.

## Community & License

- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md)
- **Code of Conduct:** See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- **Security:** Report vulnerabilities privately via [SECURITY.md](SECURITY.md)
- **License:** MIT — see [LICENSE](LICENSE)

## Contact

Built by **Vandana N.S.** 
