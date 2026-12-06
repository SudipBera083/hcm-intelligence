# HCM Intelligence — Technical Portfolio Case Study

> **Independent Engineering Project:** HCM Intelligence was architected and built independently using synthetic **Northstar Global Enterprises** data only—not for Cognizant or any client.

---

## 1. Engineering Scope & Problem Context

Enterprise HR ecosystems fail quietly when effective-dated assignments, compensation updates, and terminations drift between core HCM (e.g., Oracle Fusion HCM) and downstream HRIS/payroll systems. **HCM Intelligence** was built to solve cross-system HR data auditing as a multi-tenant control plane.

---

## 2. Demonstrated Technical Capabilities

| Domain | Implemented Engineering Work | Codebase Evidence |
|---|---|---|
| **Oracle Fusion HCM & HR Data Modeling** | Effective-dated `Assignment` & `Employee` models, Oracle REST pagination/mock connector, `VAL-001`–`VAL-018` business rules. | `backend/apps/employees/models.py`, `apps/integrations/connectors.py` |
| **REST API Integrations & Webhooks** | Versioned `/api/v1/` DRF APIs, `drf-spectacular` OpenAPI schema, SSRF-protected HMAC-SHA256 webhook delivery with retries. | `backend/apps/integrations/webhooks.py`, `views.py` |
| **Django & DRF Architecture** | Clean service layer (`apps/quality/services/`, `apps/integrations/services/`), `OrganizationScopedMixin` multi-tenancy, RBAC (`ADMIN`/`ANALYST`/`VIEWER`). | `backend/apps/accounts/`, `apps/quality/services/` |
| **React & TypeScript Frontend** | Strict-mode TypeScript SPA, JWT refresh interceptor, Executive Dashboard, 6-stage Guided Demo Center (`/demo`), Recharts analytics. | `frontend/src/pages/`, `frontend/src/api/` |
| **SQL & PostgreSQL** | Partial unique DB constraints on active tasks, `select_for_update(skip_locked=True)`, PostgreSQL 16 CI verification (`verify_postgres.py` + full test suite). | `apps/integrations/services/task_dispatch.py`, `.github/workflows/infrastructure-integration.yml` |
| **Redis & Celery** | Idempotent background task dispatch (`409 Conflict` on duplicates), transient vs. permanent failure classification, stale task recovery, Beat polling, `RedisCache`. | `apps/integrations/services/`, `config/settings.py` |
| **AI-Assisted Investigation** | Evidence-first `gather_investigation_evidence()` pipeline separating `confirmed_facts` from `possible_causes`, schema-validated Gemini client, and `deterministic-evidence-analyzer` fallback. | `backend/apps/quality/ai_service.py` |
| **Data Quality & Reconciliation** | Two-tier `EmployeeMatch` + `ReconciliationResult` engine, 4-pillar weighted quality scoring, drift & SLA analytics. | `apps/quality/services/identity_resolution.py`, `reconciliation_engine.py` |
| **Security Engineering** | `SimpleJWT` rotation + blacklisting, `validate_production_settings()` fail-fast checks, secret-redacted task errors, CSV formula-injection neutralization, non-root Gunicorn `Dockerfile`. | `config/settings.py`, `export_service.py`, `backend/Dockerfile` |
| **CI/CD & Automated Testing** | `153` backend tests (`95%` coverage), `82` Vitest tests, `9/9` Playwright E2E, `ruff`, `eslint`, `tsc`, `pip-audit`, `npm audit`, and 4 GitHub Actions workflows. | `.github/workflows/*.yml`, `frontend/e2e/enterprise-demo.spec.ts` |

---

## 3. Known Architectural Boundaries

- `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=""` by default; live external Oracle/Gemini integrations and managed cloud hosting are not yet benchmarked.
- Validation scans and reconciliation runs execute synchronously inside HTTP requests; Celery offloading is planned for >100k-employee tenants.
