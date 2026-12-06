# HCM Intelligence — External Evaluator Guide

> **Not a Publicly Hosted Demo:** HCM Intelligence is not currently hosted on a public SaaS URL. Follow this guide to run and evaluate the full **Northstar Global Enterprises** synthetic demo locally in ~10 minutes with `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=""`.

---

## 1. What HCM Intelligence Does & Who Should Evaluate It

**HCM Intelligence** is an AI-powered Enterprise HR Data Quality, Reconciliation & Integration Intelligence Platform. It acts as an independent control plane alongside HR systems of record (such as Oracle Fusion HCM and HRIS/payroll platforms) to detect discrepancies, isolate root causes, and generate audit-ready reports.

- **Who should evaluate it:** Startup founders, CTOs, HR-tech engineering leaders, Oracle HCM implementation partners, integration platform engineers, and technical hiring managers.
- **What it is NOT:** An HRMS, payroll engine, replacement for Oracle Fusion HCM, or a generic AI chatbot.

---

## 2. Local Setup (~3 Minutes)

### Prerequisites
- Python `3.12+`
- Node.js `20+` and `npm`

### Backend & Synthetic Northstar Demo Provisioning
```powershell
git clone https://github.com/SudipBera083/hcm-intelligence.git
cd hcm-intelligence
copy .env.example .env
```
Verify `.env` keeps `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=` empty.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe manage.py migrate
$env:DEMO_ADMIN_PASSWORD = "<choose-a-strong-local-password>"
.\.venv\Scripts\python.exe manage.py generate_enterprise_demo --employees 20000 --seed 42
.\.venv\Scripts\python.exe manage.py runserver 8000
```
> **Demo Account Provisioning Security:** Demo accounts are created only when `DJANGO_DEBUG=True` (or `ALLOW_DEMO_ACCOUNT_INIT=true`). Passwords are read from `DEMO_ADMIN_PASSWORD` / `DEMO_USER_PASSWORD` or generated randomly at runtime—never hardcoded in the repository.

### Frontend Startup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Swagger/ReDoc API docs are at `http://localhost:8000/api/docs/` and `http://localhost:8000/api/redoc/`.

---

## 3. 10-Minute Guided Evaluator Journey

| Time | Step | What to Test | Expected Outcome |
|---|---|---|---|
| **0:00–1:30** | **Sign In** (`/login`) | Sign in as `demo_northstar_global_enterpr` with your `DEMO_ADMIN_PASSWORD` (or register a new isolated workspace). | JWT access + rotating refresh token issued; redirects to `/dashboard`. |
| **1:30–3:00** | **Executive Dashboard** (`/dashboard`) | Inspect the `SYNTHETIC ENTERPRISE DEMO` banner, 4-pillar quality score, integration health, and `EmployeeMatch` summary. | Displays `Northstar Global Enterprises`, weighted 4-pillar breakdown (Completeness 25%, Validity 30%, Uniqueness 20%, Consistency 25%), and recent findings. |
| **3:00–4:30** | **Data Sources & Sync** (`/demo`, Stages 1–2) | Inspect **Northstar Oracle Fusion HCM** (mocked) and **Northstar Enterprise HRIS**; click **Sync Now** and confirm. | Dispatches idempotent sync task (`409 Conflict` if duplicate active); execution completes safely using synthetic data (`ORACLE_HCM_ALLOW_LIVE=false`). |
| **4:30–6:00** | **Validation Engine** (`/demo` Stage 3 & `/validation`) | Click **Run Validation Scan** (`VAL-001`–`VAL-018`) and filter results by severity/rule. | Detects seeded completeness, format, uniqueness, and business-rule violations (e.g., negative salary, invalid email, post-termination active). |
| **6:00–7:30** | **Reconciliation** (`/demo` Stage 4 & `/reconciliation`) | Execute **Run Reconciliation** across the two Northstar sources and filter field-level mismatches. | Separates `EmployeeMatch` employee counts from granular `ReconciliationResult` field diffs (`SALARY_MISMATCH`, `STATUS_MISMATCH`, `MISSING_IN_SOURCE_B`). |
| **7:30–8:45** | **AI Investigation** (`/demo` Stage 5 & `/investigations`) | Launch a 1-click **AI Investigation** on a flagged employee/mismatch. | Produces persisted evidence-backed root-cause summary + recommended actions labeled `"Deterministic Fallback (No Live LLM)"` (`deterministic-evidence-analyzer`). |
| **8:45–10:00** | **Reporting & Monitoring** (`/demo` Stage 6, `/monitoring`) | Click **Generate & Download Executive PDF**; inspect `/monitoring` and CSV export endpoints (`/api/v1/reports/export/employees/`). | Downloads database-backed ReportLab PDF (`Northstar Global Enterprises` header + synthetic disclaimer); CSV cells neutralize formula triggers (`=`, `+`, `-`, `@`). |

---

## 4. How to Evaluate the Technical Architecture

1. **Multi-Tenant Isolation:** Inspect `OrganizationScopedMixin` (`backend/apps/accounts/`) and cross-tenant IDOR tests (`apps/integrations/tests.py`, `apps/quality/tests_demo_workflow.py`).
2. **Two-Tier Reconciliation:** Inspect `backend/apps/quality/services/identity_resolution.py` and `reconciliation_engine.py`.
3. **Distributed Task Safety:** Inspect `backend/apps/integrations/services/task_dispatch.py` (`select_for_update()` + partial unique constraint) and `task_errors.py` (secret redaction).
4. **Security & Hardening:** Inspect `backend/config/settings.py` (`validate_production_settings`), `backend/apps/quality/services/export_service.py` (`sanitize_csv_cell`), and `backend/Dockerfile`.

---

## 5. Known Limitations to Keep in Mind

- All data is synthetic (`@example.test`); no live Oracle Fusion HCM connection is active (`ORACLE_HCM_ALLOW_LIVE=false`).
- AI investigations run via the deterministic evidence analyzer (`GEMINI_API_KEY=""`).
- Local `runserver` uses SQLite and eager Celery mode (`CELERY_TASK_ALWAYS_EAGER=True`); PostgreSQL 16, Redis 7, and multi-worker Celery are verified in GitHub Actions CI.
- Validation scans and reconciliation runs execute synchronously inside HTTP requests; >100k-employee workloads are planned for Celery offloading.
