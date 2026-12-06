# HCM Intelligence — Technical Credibility Brief

This document provides CTOs, principal architects, and senior engineers with a concise, verifiable overview of **HCM Intelligence**'s architecture, engineering rigor, security controls, and honest boundaries.

---

## 1. System Architecture

HCM Intelligence is a multi-tenant control plane built as a decoupled **Django REST Framework** backend and **React + TypeScript** SPA, backed by **PostgreSQL 16** (SQLite in local dev), **Redis 7**, and **Celery** workers + Beat.

- **Frontend Architecture (`frontend/`):** React + TypeScript (`~6.0.3`, strict mode), Vite (`^8.4.0`), Tailwind CSS (`^4.3.5`), `react-router-dom`, `axios` (JWT refresh interceptor), and `recharts`. Modularized across `src/api/`, `src/components/`, `src/hooks/`, `src/pages/`, and `src/types/`.
- **Backend Architecture (`backend/`):** Modular Django apps (`apps/accounts`, `apps/employees`, `apps/integrations`, `apps/quality`, `config/`). Business logic is isolated into domain service modules (`apps/quality/services/`, `apps/integrations/services/`, `apps/employees/services/`) rather than fat views.
- **API Design:** Versioned REST endpoints under `/api/v1/` with OpenAPI 3 schema generation via `drf-spectacular` (`/api/docs/`, `/api/redoc/`), pagination (`PageNumberPagination`), filtering (`django-filter`), and separate liveness (`/api/health/live/`) and readiness (`/api/health/ready/`) probes.
- **Database Architecture:** Normalized `Employee` and effective-dated `Assignment` models, `DataSource`, `IntegrationExecution`, `BackgroundTaskRun`, `SyncSchedule`, `ValidationRule`/`ValidationResult`, `EmployeeMatch`, `ReconciliationJob`/`ReconciliationResult`, `AIInvestigation`, `DataQualitySnapshot`, and `AuditLog`.

---

## 2. Distributed Processing, PostgreSQL & Redis

- **Background Task Processing (`apps/integrations/services/`):**
  - `dispatch_background_task()` uses `transaction.atomic()` + `select_for_update()` combined with a DB-enforced partial unique constraint on `ACTIVE_TASK_STATUSES` (`PENDING`, `RUNNING`) to guarantee at-most-one active sync per `(organization, idempotency_key)` and return `409 Conflict` on duplicates.
  - `task_recovery.py` recovers stale `RUNNING` tasks past `TASK_STALE_RUNNING_SECONDS` (`1800s`) using `skip_locked=True` when supported by PostgreSQL.
  - `task_errors.py` classifies exceptions into transient vs. permanent failure codes and redacts URL credentials, bearer tokens, and `key=`/`password=` secrets before persisting `error_message`.
- **Redis & Celery:** Redis 7 serves as Celery broker/result backend and—when `CELERY_TASK_ALWAYS_EAGER=False` with `CELERY_BROKER_URL` set—as Django's `RedisCache` (`build_cache_config()` in `backend/config/settings.py`). Celery Beat dispatches due `SyncSchedule` rows via `task_dispatch_due_schedules`.
- **PostgreSQL Integration:** Verified in GitHub Actions (`Infrastructure Integration`) against PostgreSQL 16, including Django migrations, `scripts/verify_postgres.py`, the full `153`-test Django suite, and multi-worker concurrency (`scripts/verify_cloud_infrastructure.py`).

---

## 3. Multi-Tenancy, Auth & Security Controls

- **Tenant Isolation:** `OrganizationScopedMixin` scopes querysets and object creation to `request.user.organization`. Cross-tenant foreign-key references (e.g., creating a `SyncSchedule` pointing to another org's `DataSource`) are rejected by serializer validation and verified by IDOR tests.
- **Authentication & RBAC:** `SimpleJWT` with `30`-minute access tokens, `7`-day rotating refresh tokens, and token blacklisting on logout/rotation; role-based permissions (`ADMIN`, `ANALYST`, `VIEWER`) enforced on mutating endpoints.
- **Security Controls:**
  - `validate_production_settings()` fails fast on startup (`DJANGO_DEBUG=False`) if `DJANGO_SECRET_KEY` is weak/default, `DJANGO_ALLOWED_HOSTS` is empty/wildcard, or `POSTGRES_PASSWORD` is missing/placeholder.
  - SSRF protection on `WebhookEndpoint` blocks loopback/private/link-local IPs, embedded credentials, metadata hostnames, and HTTP redirects (`allow_redirects=False`), with HMAC-SHA256 payload signing.
  - CSV export sanitization (`sanitize_csv_cell`) neutralizes spreadsheet formula triggers (`=`, `+`, `-`, `@`, `\t`, `\r`) even after leading whitespace or control characters while preserving numeric types.
  - Production `backend/Dockerfile` uses multi-stage `python:3.12-slim`, non-root `appuser` (`uid 1001`), `STOPSIGNAL SIGTERM`, and `exec gunicorn config.wsgi:application`.

---

## 4. AI Investigation & Synthetic Data Architecture

- **AI Investigation (`apps/quality/ai_service.py`):** `gather_investigation_evidence()` queries persisted DB facts (employee records, validation failures, reconciliation mismatches, recent execution failures) first, separates `confirmed_facts` from `possible_causes`, calls Gemini only if `GEMINI_API_KEY` is configured, and falls back to `deterministic-evidence-analyzer` otherwise.
- **Synthetic Data (`apps/employees/services/enterprise_demo_engine.py`):** Deterministic generator (`generate_enterprise_demo`) creates the **Northstar Global Enterprises** workspace (`20,000` logical employees across two synthetic sources with seeded quality defects and cross-system discrepancies).

---

## 5. CI/CD & Testing Strategy

Four GitHub Actions workflows enforce quality on `main`:
1. `CI` (`.github/workflows/ci.yml`): Ruff lint/format, Django system/migration checks, `153` backend tests with `>=85%` coverage gate, ESLint, `tsc --noEmit`, Vitest (`82` tests), and Vite build.
2. `Infrastructure Integration` (`.github/workflows/infrastructure-integration.yml`): PostgreSQL 16 + Redis 7 + 2 Celery workers + Celery Beat.
3. `Security Dependency Audit` (`.github/workflows/security.yml`): `pip-audit --strict` + `npm audit --audit-level=high`.
4. `Docker Build & Deployment Simulation` (`.github/workflows/docker-build.yml`): Buildx image build, non-root/Gunicorn inspection, Compose validation, and full container stack simulation.

---

## 6. Explicit Limitations & Unverified Areas

- **No Live External Integrations Verified:** `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=""` by default; neither a live Oracle Fusion HCM pod nor live Gemini API latency/quality has been externally benchmarked.
- **Synchronous Scan/Reconcile Endpoints:** `run-scan` and `reconciliation-jobs/run` execute within atomic HTTP requests; >100k-employee workloads are planned for Celery offloading.
- **Managed Cloud Ops Unprovisioned:** TLS ingress, managed PostgreSQL PITR backups, KMS secret rotation, and centralized APM are documented in `docs/DEPLOYMENT_READINESS.md` rather than deployed.
