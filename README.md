# HCM Intelligence

**AI-Powered Enterprise HR Data Quality, Reconciliation & Integration Intelligence.**

[![CI](https://github.com/sudipbera083/hcm-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/sudipbera083/hcm-intelligence/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-indigo.svg)](LICENSE)
[![Release](https://img.shields.io/badge/Version-v0.5.0-emerald.svg)](#)

> **Important:** HCM Intelligence is **not** an HRMS or employee management application. It is an enterprise data quality, cross-system reconciliation, and integration intelligence platform built for HR technology startups and HR data engineering teams.

---

## 1. Project Overview

Modern organizations run employee data across multiple disconnected systems—core HRIS, payroll, benefits, identity providers, and analytics warehouses. **HCM Intelligence** connects these systems, validates employee and assignment records against configurable rules, resolves cross-system identities, detects field-level drift, scores data quality across four transparent dimensions, and provides AI-assisted root-cause investigations.

---

## 2. Problem Statement

HR data integrations silently fail or drift:
- Terminated employees remain `ACTIVE` in downstream systems.
- Compensation or department changes fail to sync, causing payroll and reporting errors.
- Missing required identifiers, negative salaries, or malformed emails break downstream pipelines.
- Engineering teams spend hours manually correlating logs across systems without a unified data quality score or audit trail.

---

## 3. Product Vision

Provide HR technology startups and enterprise integration teams with a single, multi-tenant control plane to **measure**, **validate**, **reconcile**, and **investigate** HR data pipelines—with strict organization-level isolation and read-only safety guarantees.

---

## 4. Key Features & Implementation Status

### Implemented Features
- **Multi-Tenant JWT Authentication & Isolation**: Organization registration, JWT login/refresh (`/api/v1/auth/`), and strict `OrganizationScopedMixin` queryset isolation.
- **Employee Identity Resolution**: Exact `employee_number` matching (`100%` confidence), configurable field matching (`email`, `full_name`, `department`, `hire_date`), intra-source duplicate detection, missing employee detection, and manual review status (`AUTO_MATCHED`, `PENDING_REVIEW`, `CONFIRMED`, `REJECTED`).
- **Configurable Validation Engine**: Evaluates active `ValidationRule` definitions across required fields, email format, non-negative/missing salary, employment status enums, effective dates vs. hire dates, intra-source duplicates, and `Assignment` status, with on-demand scans and `OPEN` / `ACKNOWLEDGED` / `RESOLVED` triage.
- **Cross-System Reconciliation Engine**: Compares two `DataSource` instances across salary, department, employment status, effective date, email, and name; detects missing and duplicate records; runnable directly from the UI.
- **Transparent 4-Pillar Data Quality Scoring**: Computes **Completeness (25%)**, **Validity (30%)**, **Uniqueness (20%)**, and **Consistency (25%)** plus an overall weighted score.
- **AI Investigation & Deterministic Fallback**: Gathers real `ValidationResult`, `ReconciliationResult`, `IntegrationExecution`, and `Employee` evidence; integrates with Gemini API when `GEMINI_API_KEY` is set, and provides a deterministic evidence-based fallback when disabled.
- **Execution Monitoring & Retries**: Tracks `IntegrationExecution` and Celery `BackgroundTaskRun` runs (`sync-async` and `retry`) with duration, processed/failed counts, retry count, and error messages.
- **Scheduled Synchronization**: Configurable `SyncSchedule` (`MANUAL`, `HOURLY`, `DAILY`, `WEEKLY`) per data source with overlapping-job prevention.
- **Outbound Webhook Engine**: HMAC-SHA256 signed webhook deliveries (`SYNC_COMPLETED`, `SYNC_FAILED`, `CRITICAL_VALIDATION_FAILURE`, `CRITICAL_RECONCILIATION_MISMATCH`, `AI_INVESTIGATION_COMPLETED`) with bounded retries and delivery history.
- **Oracle Fusion HCM Connector & Extraction**: Credential-independent, read-only Oracle REST connector supporting paginated **Employee** and **Assignment** extraction (multiple assignments, `legal_employer`, effective dates) with `ORACLE_HCM_ALLOW_LIVE=false` safety gate and deterministic mocked REST pages (`mock_mode: true`).
- **Idempotent Synchronization**: Tracks `records_extracted`, `records_created`, `records_updated`, `records_unchanged`, `records_failed`, and `duration_ms` without duplicating or auto-deleting missing records.
- **Celery Background Processing & Optional Redis**: 7 tracked Celery tasks (`BackgroundTaskRun`) with retry policies, idempotency keys, and graceful `CELERY_TASK_ALWAYS_EAGER=True` fallback when Redis is unavailable locally.
- **Real CSV & PDF Reporting**: Live CSV exports and ReportLab PDF reports (`executive-quality`, `reconciliation`, `validation`, `integration-health`, `ai-investigation`).
- **Executive Analytics, Drift Detection, SLA & Risk Scoring**: Computes organization-scoped data quality analytics, integration reliability metrics, deterministic root-cause grouping, historical HR data drift (`OPEN`, `RECURRING`, `RESOLVED`), configurable `IntegrationSLAPolicy` compliance, and transparent 0–100 risk prioritization scores.

### Simulated Features
- **Mock HRIS Connectors & Synthetic Dataset**: `MockHRISConnector` and `python manage.py seed_demo_data` provide realistic synthetic `@example.test` employee records, assignments, and intentional data anomalies for local development and testing.

### Features Requiring External Credentials
- **Oracle Fusion HCM Connector**: Read-only connector (`OracleFusionHCMConnector`) reading `ORACLE_HCM_BASE_URL`, `ORACLE_HCM_USERNAME`, and `ORACLE_HCM_PASSWORD` from environment variables with an explicit `ORACLE_HCM_ALLOW_LIVE=false` safety gate. Supports mocked paginated REST responses (`config_json={"mock_mode": true}`) for development and testing.
- **Gemini AI Synthesis**: Requires `GEMINI_API_KEY` in the environment; otherwise uses the built-in deterministic evidence analyzer.
- **PostgreSQL Database**: Supported via `DB_ENGINE=postgresql`; defaults to SQLite for zero-config local development and CI.

### Incomplete / Roadmap Features (Phase 6)
- **Live Oracle Fusion HCM Verification**: Connector is implemented and tested against mocked Oracle REST pages; live authentication remains gated (`ORACLE_HCM_ALLOW_LIVE=false`) until authorized sandbox credentials are confirmed safe to use.
- **Live Gemini & Distributed Redis/Celery Worker Verification**: Verified via mocked HTTP and Celery eager mode; live Gemini API calls and a distributed Redis + Celery Beat worker process remain to be verified in staging/production.
- **Generic REST Ingestion & Docker Compose**: Full record ingestion mapping for `GenericRESTConnector` and production Docker Compose manifests.

---

## 5. Architecture Overview

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full system topology and module breakdown.

- **Backend (`backend/`)**: Django + Django REST Framework + SimpleJWT + `drf-spectacular` (OpenAPI 3).
- **Frontend (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS + Recharts + Lucide React + Axios.
- **Database**: 13 normalized models with UUID primary keys, composite indexes, and organization-level isolation ([docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md)).

---

## 6. Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12+, Django, Django REST Framework, SimpleJWT, Celery, Redis, ReportLab, drf-spectacular |
| **Frontend** | React, TypeScript, Vite, Tailwind CSS, Recharts, Lucide React, Axios |
| **Database** | PostgreSQL (production), SQLite (local dev & CI) |
| **AI** | Google Gemini API (optional, via `GEMINI_API_KEY`) + Deterministic Evidence Analyzer |
| **Testing & CI** | Django `APITestCase`, Vitest, React Testing Library, GitHub Actions |

---

## 7. Application Screenshots

### Dashboard & 4-Pillar Data Quality Score
![Dashboard](screenshots/dashboard.png)

### Data Sources & Connector Status
![Data Sources](screenshots/data-sources.png)

### Employee Records Explorer
![Employee Records](screenshots/employee-records.png)

### Data Validation Engine & Triage
![Data Validation](screenshots/data-validation.png)

### Cross-System Reconciliation
![Reconciliation](screenshots/reconciliation.png)

### AI Investigation (Confirmed Facts vs. Possible Causes)
![AI Investigation](screenshots/ai-investigation.png)

### Integration Execution Monitoring
![Monitoring](screenshots/monitoring.png)

### CSV Reporting Exports
![Reports](screenshots/reports.png)

---

## 8. Installation Instructions

```powershell
git clone https://github.com/sudipbera083/hcm-intelligence.git
cd hcm-intelligence
copy .env.example .env
```

---

## 9. Backend Configuration

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo_data
.\.venv\Scripts\python.exe manage.py runserver 8000
```

Demo credentials created by `seed_demo_data`:
- **Username:** `demo`
- **Password:** `DemoPassword123!`

---

## 10. Frontend Configuration

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

---

## 11. Environment Variables

See [.env.example](.env.example) for all configuration options:
- `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`
- `DB_ENGINE` (`sqlite` or `postgresql`), `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`
- `CORS_ALLOWED_ORIGINS`, `VITE_API_BASE_URL`
- `GEMINI_API_KEY`, `GEMINI_MODEL` (optional)
- `ORACLE_HCM_BASE_URL`, `ORACLE_HCM_USERNAME`, `ORACLE_HCM_PASSWORD` (optional, read-only)

---

## 12. Database Configuration

- **Local Development / CI**: `DB_ENGINE=sqlite` (default) uses `backend/db.sqlite3`.
- **PostgreSQL**: Set `DB_ENGINE=postgresql`, uncomment `psycopg[binary]` in `backend/requirements.txt`, and configure `POSTGRES_*` in `.env`.

---

## 13. API Documentation

Interactive OpenAPI 3 documentation is served automatically when the backend is running:
- **Swagger UI:** `http://localhost:8000/api/docs/`
- **ReDoc:** `http://localhost:8000/api/redoc/`
- **OpenAPI Schema:** `http://localhost:8000/api/schema/`

Full endpoint reference: [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md).

---

## 14. Oracle Fusion HCM Integration

`OracleFusionHCMConnector` (`backend/apps/integrations/connectors.py`) is strictly **read-only** and reads credentials exclusively from environment variables (`<PREFIX>_BASE_URL`, `<PREFIX>_USERNAME`, `<PREFIX>_PASSWORD`). It never stores passwords in the database and never performs destructive actions. If environment variables are absent, it reports `UNCONFIGURED`.

---

## 15. Gemini AI Configuration

Set `GEMINI_API_KEY` (and optionally `GEMINI_MODEL`, defaulting to `gemini-2.5-flash`) in `.env`. When unset, `GeminiInvestigationService` automatically falls back to a deterministic evidence-based analyzer that separates confirmed database facts from possible causes.

---

## 16. Testing Instructions

```powershell
# Backend (Django system checks, migrations check, and unit/API tests)
cd backend
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test

# Frontend (Vitest + TypeScript + Vite production build)
cd frontend
npm test -- --run
npm run build
```

---

## 17. Security Considerations

- Organization-level queryset isolation via `OrganizationScopedMixin`.
- `DataSourceSerializer` rejects and masks sensitive keys (`password`, `secret`, `token`, `api_key`).
- No hardcoded secrets or credentials anywhere in source control.
- Full security details: [docs/SECURITY.md](docs/SECURITY.md).

---

## 18. Project Roadmap

See [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) for completed phases and Phase 3 roadmap items (Celery/Redis async workers, live Oracle sandbox verification, PDF reports).

---

## 19. Contribution Guidelines

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

---

## 20. License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
