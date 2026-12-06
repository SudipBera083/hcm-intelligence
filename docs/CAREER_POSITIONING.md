# Career Positioning Strategy

**Profile:** Oracle Fusion HCM Technical Professional (Oracle Fusion HCM, SQL/PL/SQL, BI Publisher, OTBI, HCM Extracts, Oracle REST APIs, OIC exposure) who independently architected and built **HCM Intelligence** (Python/Django/DRF, Celery/Redis, PostgreSQL, React/TypeScript, Docker, Playwright E2E).

> **Strict Attribution Rule:** HCM Intelligence is an independent personal engineering project using synthetic Northstar data only—never represented as Cognizant work or built with confidential employer/client data.

---

## 1. Role Fit Overview

| Target Role | Fit Today | Summary |
|---|---|---|
| **1. Integration Engineer** | **Strongest Match** | Combines Oracle Fusion HCM integration depth with Python/Django, Celery/Redis idempotency, and SSRF-safe webhooks. |
| **2. Backend Engineer** | **Strongest Match** | Full Django/DRF service architecture, PostgreSQL constraints/locking, multi-tenancy, and `95%` test coverage (`153` tests). |
| **3. Founding Engineer** | **Strongest Match** | 0-to-1 ownership across backend, React/TypeScript, Docker, 4 CI workflows, Playwright E2E, and product/GTM docs. |
| **4. Oracle HCM Technical Consultant** | **Strongest Domain Match** | Bridges Oracle Fusion HCM effective-dated models/OTBI/HDL with modern Python reconciliation automation. |
| **5. AI Engineer — Enterprise Applications** | **Good Match (Prep Needed)** | Evidence-first DB pipeline + schema-validated Gemini client + deterministic fallback. |
| **6. Growth Engineer** | **Moderate Match (Prep Needed)** | Guided `/demo` onboarding and evaluator UX; lacks A/B funnel instrumentation. |

---

## 2. Detailed Role Breakdown

### 1. Founding Engineer
- **Relevant Project Experience:** 0-to-1 architecture, implementation, security hardening, CI/CD, and GTM packaging of HCM Intelligence.
- **Demonstrated Skills:** Full-stack ownership (Django/DRF, React/TS, PostgreSQL, Redis/Celery, Docker, Playwright, product positioning).
- **Evidence:** `153` backend tests, `82` Vitest tests, `9/9` Playwright E2E, 4 passing GitHub Actions workflows, `docs/FOUNDER_SHOWCASE.md`.
- **Remaining Skill Gaps:** Live cloud production ops (AWS/GCP/Render, TLS ingress, APM/alerting) and live customer discovery.
- **Interview Discussion Points:** Trade-offs between SQLite dev ergonomics and PostgreSQL CI parity; why `/demo` was built as a persisted 6-stage state machine.

### 2. Backend Engineer
- **Relevant Project Experience:** Service-layer refactoring (`apps/quality/services/`, `apps/integrations/services/`), multi-tenant RBAC, and distributed task safety.
- **Demonstrated Skills:** Django ORM optimization, `select_for_update(skip_locked=True)`, partial unique indexes, `SimpleJWT` rotation/blacklist, CSV/PDF security.
- **Evidence:** `backend/apps/integrations/services/task_dispatch.py`, `backend/apps/quality/services/export_service.py`, `backend/config/settings.py` (`validate_production_settings`).
- **Remaining Skill Gaps:** PostgreSQL `EXPLAIN ANALYZE` tuning at >100k rows and async Celery offloading for `run-scan`/`reconciliation-jobs/run`.
- **Interview Discussion Points:** Handling the PostgreSQL `\x00` NUL-byte `DataError` in `tests_export_security.py`; separating `EmployeeMatch` from `ReconciliationResult`.

### 3. Integration Engineer
- **Relevant Project Experience:** `OracleFusionHCMConnector`, `MockHRISConnector`, SSRF-safe HMAC webhooks, retry error classification, and secret redaction.
- **Demonstrated Skills:** REST pagination, idempotency keys, transient vs. permanent failure classification, Celery Beat schedule dispatching.
- **Evidence:** `backend/apps/integrations/connectors.py`, `webhooks.py`, `task_errors.py`, `tests_retry_classification.py`, `verify_cloud_infrastructure.py`.
- **Remaining Skill Gaps:** Live multi-vendor OAuth2/rate-limit edge cases across Workday, ADP, Finch, or Merge.
- **Interview Discussion Points:** Why `ORACLE_HCM_ALLOW_LIVE=false` by default and how `SanitizedTaskError` prevents credential leakage in DB logs.

### 4. Oracle HCM Technical Consultant
- **Relevant Project Experience:** Modeling effective-dated `Assignment` & `Employee` structures and HR-specific validation (`VAL-001`–`VAL-018`) for cross-system reconciliation.
- **Demonstrated Skills:** Oracle Fusion HCM domain modeling (Worker/Assignment/effective dating, OTBI/BIP/HDL concepts) paired with Python automation.
- **Evidence:** `backend/apps/employees/models.py`, `apps/quality/services/validation_rules.py`, `reconciliation_engine.py`.
- **Remaining Skill Gaps:** Live Oracle pod cutover testing (`ORACLE_HCM_ALLOW_LIVE=true`) and native HDL file export generation.
- **Interview Discussion Points:** Why Workday/HRIS flat models diverge from Oracle effective-dated rows and how two-tier reconciliation avoids double-counting.

### 5. AI Engineer — Enterprise Applications
- **Relevant Project Experience:** Designing `GeminiInvestigationService` with DB evidence gathering and deterministic fallback.
- **Demonstrated Skills:** Grounded context assembly (`gather_investigation_evidence`), JSON schema validation, graceful degradation (`deterministic-evidence-analyzer`).
- **Evidence:** `backend/apps/quality/ai_service.py`, `apps/quality/tests_ai_service.py`.
- **Remaining Skill Gaps:** Live LLM evaluation harnesses, prompt/token/latency benchmarking, and vector/RAG pipelines.
- **Interview Discussion Points:** Why ungrounded LLM output is unsafe for payroll auditing and how `confirmed_facts` vs. `possible_causes` are enforced.

### 6. Growth Engineer
- **Relevant Project Experience:** Designing the 6-stage Guided Demo Center (`/demo`), 10-minute evaluator journey, and illustrative ROI framing.
- **Demonstrated Skills:** Product onboarding UX, self-serve evaluation flows, technical GTM documentation.
- **Evidence:** `frontend/src/pages/DemoCenterPage.tsx`, `docs/EXTERNAL_EVALUATOR_GUIDE.md`, `docs/BUSINESS_VALUE_AND_ROI.md`.
- **Remaining Skill Gaps:** Product analytics telemetry (PostHog/Amplitude), A/B experimentation, and funnel conversion metrics.
- **Interview Discussion Points:** Reducing time-to-first-aha for technical evaluators without exposing unauthenticated production data.
