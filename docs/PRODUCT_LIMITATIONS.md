# HCM Intelligence — Product Limitations & Honest Boundaries

1. **Synthetic Data Only:** All demonstrations use the deterministic **Northstar Global Enterprises** generator (`@example.test` emails). No real customer or employee PII exists.
2. **Live Oracle Integration Disabled (`ORACLE_HCM_ALLOW_LIVE=false`):** `OracleFusionHCMConnector` is verified in mocked REST and failure-handling test modes, not against a live Oracle Fusion HCM customer pod.
3. **Live Gemini Synthesis Unverified Externally (`GEMINI_API_KEY=""`):** `GeminiInvestigationService` is verified in deterministic fallback mode and mocked error/JSON-malformed unit tests; live Gemini API latency/quality is not externally benchmarked.
4. **Local Benchmarks Are SQLite-Based:** Playwright E2E timings (`766 ms` login, `941 ms` validation, `2,651 ms` reconciliation on `5,000` logical employees) reflect local Windows SQLite, not production PostgreSQL throughput.
5. **Docker Build & Deployment Simulation Not Locally Executed:** Workstation Docker Desktop daemon is offline; `.github/workflows/docker-build.yml` passed in GitHub Actions (Buildx image build, Compose validation, and container simulation), while local Docker execution remains unverified on this workstation.
6. **Managed Production Infrastructure Unprovisioned:** TLS ingress, managed PostgreSQL PITR backups, external KMS/secrets rotation, and centralized APM/JSON log aggregation are documented in `docs/DEPLOYMENT_READINESS.md` but not provisioned.
7. **Synchronous Validation & Reconciliation APIs:** `run-scan` and `reconciliation-jobs/run` execute inside atomic HTTP transactions; >100k-employee workloads should offload these to Celery tasks.
