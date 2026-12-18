# RAG-Verdict (v1.0.0)

Standalone, model-agnostic **AI governance control plane** for enterprise RAG systems. Designed to sit in front of any retrieval pipeline or LLM provider to enforce security boundaries, isolate multi-tenant caching, and audit response grounding before delivery.

Zero heavy C++/ONNX dependencies. Runs offline in CI or alongside live enterprise endpoints.

## Core Capabilities

1. **Ingress & Egress Security Shield**
   - Screens incoming queries for prompt injection, obfuscated payloads, and privilege escalation attempts.
   - Quarantines untrusted or unauthorized retrieved context before generation.
   - Redacts sensitive PII and secrets on egress with configurable regional compliance packs and cross-tier numeric leak prevention.

2. **Multi-Tenant Access-Scoped Caching**
   - Two-tier caching strategy (exact-match ahead of semantic similarity) strictly partitioned by tenant, role scope, and clearance level.
   - Supports event-driven invalidation when source documents are superseded.

3. **Adversarial Grounding Evaluation**
   - Independent multi-agent review pipeline comparing competing defense and critique briefs with bias-mitigation safeguards.
   - Pre-judgment deterministic verification paired with adaptive escalation tiers to balance rigor and latency.
   - Tamper-evident audit logging with OpenTelemetry-compatible observability attributes.

## Production System Boundary

- **Control Plane (Owned by RAG-Verdict):** Grounding verification, safety enforcement, access-scoped caching, and audit telemetry.
- **Integration Layer:** Drop-in Python wrapper and OpenAI-compatible sidecar gateway.
- **Upstream Pipeline:** Ingestion, chunking, embedding, and hybrid retrieval remain decoupled in your existing RAG stack.

## Measured Local Telemetry (Offline Sanity Run)

- Ingress Shield block latency: **0.153 ms**
- L1 exact-match cache hit latency: **3.826 ms**
- Cross-tier cache leakage: **0.0%**
- Deterministic fast-gate avg latency: **18.52 ms**
- Calibration sanity check (`4` synthetic cases): `cohens_kappa = 1.0`, `accuracy = 1.0`

## Status & Next Steps

- `v1.0.0` released and verified locally (`pytest` suite green).
- **Planned (`v2.0.0`):** Human-in-the-loop feedback calibration, expanded labeled golden benchmark, and optional agentic workflow governance.

## Contributing & Community Standards

- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on submitting issues, bug reports, and pull requests.
- **Code of Conduct:** All participants are expected to follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- **Security:** Report vulnerabilities or policy bypasses privately according to [SECURITY.md](SECURITY.md) — do not open public issues for security disclosures.

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.

## Contact

Built by **Vandana N.S.** 
