# HCM Intelligence — Technical Case Study

**Author:** Independent Project (`HCM Intelligence`)  
**Stack:** Python 3.12, Django, DRF, SimpleJWT, Celery, Redis, PostgreSQL 16 / SQLite, ReportLab, React, TypeScript (strict), Vite, Tailwind CSS, Playwright.

---

## 1. Problem & Architectural Goal
Enterprise HR landscapes split employee and assignment records across core HCM (e.g., Oracle Fusion HCM), regional HRIS, and payroll. When pipelines fail partially or schemas drift, discrepancies accumulate silently. The engineering goal was to build a **multi-tenant, fault-tolerant HR data quality and reconciliation control plane** that separates deterministic verification from optional LLM synthesis.

## 2. Core Engineering Decisions
1. **Multi-Tenancy (`OrganizationScopedMixin`):** Every `ViewSet`, `APIView`, and Celery task enforces `organization_id` ownership (`401` anonymous, `403` unassigned, `404` cross-tenant).
2. **Modular Backend Services:** Refactored monolithic modules into cohesive packages: `apps/quality/views/` (`dashboard.py`, `demo.py`, `validation.py`, `reconciliation.py`, `investigations.py`, `analytics.py`, `reports.py`), `apps/quality/services/` (`validation_engine.py`, `validation_rules.py`, `identity_resolution.py`, `reconciliation_engine.py`, `scoring_engine.py`), and `apps/integrations/services/` (`task_dispatch.py`, `task_execution.py`, `task_retry.py`, `task_errors.py`, `task_recovery.py`, `task_monitoring.py`).
3. **Two-Tier Reconciliation Counting:** `EmployeeMatch` guarantees mutually exclusive employee outcomes (`total_compared = matched + mismatched + missing_a + missing_b + duplicate`), while `ReconciliationResult` captures granular field-level findings.
4. **DB-Enforced Celery Idempotency & Secret Sanitization:** `dispatch_background_task()` uses `select_for_update()` + partial unique index on `ACTIVE_TASK_STATUSES` (`409 Conflict` on duplicate active sync). `_sanitize_error_detail()` redacts URL credentials, auth headers, and secret tokens before raising `SanitizedTaskError`.
5. **Deterministic AI Fallback:** `GeminiInvestigationService` gathers persisted evidence (`Employee`, `Assignment`, `ValidationResult`, `ReconciliationResult`) and falls back deterministically (`deterministic-evidence-analyzer`) when `GEMINI_API_KEY` is unset or unreachable.
6. **Hardened Container & CI Gates:** Multi-stage `python:3.12-slim` Gunicorn image (`appuser`, `STOPSIGNAL SIGTERM`, `/api/health/live/` + `/api/health/ready/`), dedicated Compose `migrate` service, `pip-audit` + `npm audit` (`0` vulnerabilities), Ruff, ESLint, `tsc --noEmit`, 152 backend tests (95% coverage), 82 frontend tests, and 9/9 Playwright E2E tests.

## 3. Verification & Honest Boundaries
- **Verified Locally:** 152 backend tests (151 passed, 1 skipped, 95% coverage), 82 frontend tests, 9/9 Playwright E2E (`5,000` logical employees on isolated SQLite; login `766 ms`, validation `941 ms`, reconciliation `2,651 ms`, PDF `930 ms`).
- **Verified in CI:** PostgreSQL 16 + Redis 7 + 2 Celery Workers + Celery Beat (`.github/workflows/infrastructure-integration.yml`).
- **Not Yet Externally Verified:** Live Oracle Fusion HCM (`ORACLE_HCM_ALLOW_LIVE=false`), live Gemini synthesis (`GEMINI_API_KEY=""`), `docker-build.yml` GitHub Actions execution (local Docker daemon offline), and managed production cloud hosting.
