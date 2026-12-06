# HCM Intelligence — Roadmap & Known Limitations

This document separates implemented capabilities from planned work and unverified external integrations.

---

## 1. Completed (Implemented & Locally Tested / CI Verified)

- Multi-tenant JWT authentication (`SimpleJWT` rotation + blacklist), RBAC, and `OrganizationScopedMixin` tenant isolation.
- Normalized `Employee` and effective-dated `Assignment` data model.
- Configurable validation engine (`VAL-001` through `VAL-018`) with severity/status triage.
- Cross-system `EmployeeMatch` identity resolution and `ReconciliationJob` / `ReconciliationResult` discrepancy detection.
- 4-pillar data quality scoring, executive analytics, SLA policies, drift tracking, and risk prioritization.
- Deterministic evidence-backed AI investigation engine (`deterministic-evidence-analyzer`) with `AIInvestigation` persistence.
- Formula-injection-protected CSV exports and ReportLab PDF reports (including enhanced `executive-quality` PDF).
- Celery + Redis distributed task dispatch with DB-enforced idempotency, failure classification, stale recovery, and secret-redacted errors (verified in CI with PostgreSQL 16, Redis 7, 2 Celery workers, and Celery Beat).
- React + TypeScript strict-mode SPA with URL routing, Executive Dashboard, and Guided Demo Center (`/demo`).

---

## 2. In Progress / Partially Verified

- **Browser-Level End-to-End Verification & Screenshots:** `/demo` and updated Day 13.2.28–13.2.29 UI flows are verified via Vitest + React Testing Library (`jsdom`), but full headless browser E2E tests (Playwright/Cypress) and updated `/demo` browser screenshots are not yet captured.

---

## 3. Planned Improvements

- **Browser-Level E2E Test Suite:** Add Playwright tests covering login, `/demo` full workflow execution, PDF download, and multi-page navigation against a live local backend.
- **Asynchronous Validation & Reconciliation Jobs:** Offload large-scale (>100k employee) validation scans and reconciliation runs to Celery workers with progress tracking.
- **Streaming Report Exports:** Stream large CSV/PDF exports using `StreamingHttpResponse` or background object-storage jobs.
- **Multi-Organization Switcher / RBAC Enhancements:** Optional admin-level workspace switching and granular field-level PII masking controls.
- **Frontend Observability:** Structured error boundary telemetry and Web Vitals reporting.
- **Audit & Compliance Exports:** Immutable audit-trail retention policies and SOC 2 evidence export packs.

---

## 4. Externally Unverified (Requires Live Infrastructure / Credentials)

- **Production PostgreSQL & Multi-Worker Redis Runtime:** Verified in GitHub Actions ephemeral containers, not yet benchmarked on production-sized persistent infrastructure.
- **Live Oracle Fusion HCM Integration:** Requires authorized sandbox/production Oracle credentials and `ORACLE_HCM_ALLOW_LIVE=true`.
- **Live Gemini LLM Synthesis:** Requires `GEMINI_API_KEY` and external API verification.
- **Production Cloud Deployment:** Container orchestration, TLS ingress, automated PostgreSQL backups, and external APM/alerting.
