# HCM Intelligence — Enterprise Demo Runbook

This runbook enables an evaluator unfamiliar with the codebase to initialize, run, and demonstrate the **Northstar Global Enterprises** synthetic enterprise HR data quality workflow end to end.

---

## 1. Preparation

### 1.1 Safety & Environment Configuration
Ensure `.env` (copied from `.env.example`) keeps external integrations disabled:
```env
DJANGO_DEBUG=True
DB_ENGINE=sqlite
ORACLE_HCM_ALLOW_LIVE=false
GEMINI_API_KEY=
CELERY_TASK_ALWAYS_EAGER=True
```

### 1.2 Database Setup & Synthetic Dataset Generation
Run from `backend/`:
```powershell
.\.venv\Scripts\python.exe manage.py migrate
$env:DEMO_ADMIN_PASSWORD = "<set-a-strong-local-password>"
.\.venv\Scripts\python.exe manage.py generate_enterprise_demo --employees 20000 --seed 42
```
- Creates **Northstar Global Enterprises** (`industry="SYNTHETIC_ENTERPRISE_DEMO"`, `plan_tier="ENTERPRISE"`), two synthetic sources (**Northstar Oracle Fusion HCM** and **Northstar Enterprise HRIS**), ~20,000 logical employees (~39,800 source records), validation rules `VAL-001`–`VAL-018`, reconciliation matches/findings, and initial deterministic investigations.
- **Demo Account Access:** Creates user `demo_northstar_global_enterpr` with the password supplied via `DEMO_ADMIN_PASSWORD` (or a generated `secrets.token_urlsafe(16)` password when `DJANGO_DEBUG=True`). Never hardcode or commit demo passwords.

### 1.3 Start Backend & Frontend
```powershell
# Terminal 1 (backend/)
.\.venv\Scripts\python.exe manage.py runserver 8000

# Terminal 2 (frontend/)
npm run dev
```
Open `http://localhost:5173`.

---

## 2. Demonstration Script (12 Steps)

### Step 1: Log In
- **What you see:** `/login` sign-in screen. Sign in with `demo_northstar_global_enterpr` and your configured `DEMO_ADMIN_PASSWORD`.
- **Business problem:** Organization-scoped access control ensures each enterprise tenant only sees its own HR pipeline data.
- **Backend capability:** `POST /api/v1/auth/login/` (`SimpleJWT` access + rotating blacklisted refresh tokens).
- **Expected result:** Redirect to `/dashboard`.

### Step 2: Open Executive Dashboard (`/dashboard`)
- **What you see:** `OrganizationHeader` with `Northstar Global Enterprises`, `SYNTHETIC ENTERPRISE DEMO` badge, Data Quality Score, 6 clickable KPI cards, 4-pillar quality breakdown, and `EmployeeMatch` reconciliation summary.
- **Business problem:** Executives need an instant, single-screen view of enterprise HR data health without querying multiple HRIS logs.
- **Backend capability:** `GET /api/v1/dashboard/summary/` (1 HTTP request, zero N+1 queries).
- **Expected result:** Persisted Northstar KPIs and charts render cleanly.

### Step 3: Explain Organization & Synthetic Sources
- **What you see:** Two connected sources: `Northstar Oracle Fusion HCM` (`Synthetic / Mock Mode`) and `Northstar Enterprise HRIS` (`MOCK_HRIS`).
- **Business problem:** Disconnected core HCM and downstream HRIS/payroll systems drift over time.
- **Backend capability:** `DataSource` model + `OracleFusionHCMConnector` (`mock_mode=True`) / `MockHRISConnector`.
- **Expected result:** Clear distinction between synthetic/mock sources and live integrations.

### Step 4: Open Guided Demo Center (`/demo`)
- **What you see:** 6-stage progress cards (`Data Sources`, `Synchronization`, `Validation`, `Reconciliation`, `Investigation`, `Reporting`) with persisted status badges (`COMPLETED`, `NEEDS_ATTENTION`, `RUNNING`, `FAILED`, `NOT_STARTED`).
- **Business problem:** Evaluators and operators need a structured workflow rather than disconnected admin screens.
- **Backend capability:** `GET /api/v1/demo/workflow/`.
- **Expected result:** Stage statuses match persisted DB state and survive page refresh.

### Step 5: Execute Synchronization
- **What you see:** Click **Sync Now** on a source, review the confirmation dialog, and click **Start Synchronization**.
- **Business problem:** Re-syncing enterprise sources must be idempotent (`409 Conflict` if already active) and non-destructive when data is unchanged.
- **Backend capability:** `POST /api/v1/data-sources/<id>/sync-async/` -> `dispatch_background_task(task_sync_data_source)`.
- **Expected result:** Execution completes with `records_unchanged` preserved and zero duplicate records created.

### Step 6: Run Data Validation
- **What you see:** Click **Run Validation Scan** and confirm in the dialog.
- **Business problem:** Catch missing IDs, invalid emails, negative salaries, and effective-date violations before payroll runs.
- **Backend capability:** `POST /api/v1/validation-rules/run-scan/` (`VAL-001`–`VAL-018`).
- **Expected result:** Updated open failure counts by severity and top triggered rules.

### Step 7: Run Cross-System Reconciliation
- **What you see:** Select `Northstar Oracle Fusion HCM` vs `Northstar Enterprise HRIS`, click **Execute Reconciliation**, and confirm.
- **Business problem:** Quantify matched vs. mismatched vs. missing employees across two HR systems.
- **Backend capability:** `POST /api/v1/reconciliation-jobs/run/` (`run_reconciliation` + `resolve_identities`).
- **Expected result:** Mutually exclusive `EmployeeMatch` counts (`Compared`, `Matched`, `Mismatched`, `Missing in A`, `Missing in B`, `Duplicates`).

### Step 8: Inspect a Salary Mismatch
- **What you see:** In the Stage 4 findings table, select Category = `Salary Mismatch`. Click an employee ID link.
- **Business problem:** Compensation discrepancies between core HCM and HRIS cause payroll errors.
- **Backend capability:** `GET /api/v1/reconciliation-results/?mismatch_type=SALARY_MISMATCH&page=1`.
- **Expected result:** Paginated field-level rows showing `Source A` vs `Source B` salary values and direct link to `/employees`.

### Step 9: Inspect a Missing Employee
- **What you see:** Change Category filter to `Missing Employee`.
- **Business problem:** Employees present in one HR system but absent in another represent onboarding/offboarding sync gaps.
- **Backend capability:** `GET /api/v1/reconciliation-results/?mismatch_type=MISSING_EMPLOYEE&page=1`.
- **Expected result:** Filtered missing-employee findings with severity and status badges.

### Step 10: Launch an AI Investigation
- **What you see:** In Stage 5, click an **Investigate ...** button for a persisted target finding.
- **Business problem:** Analysts spend hours correlating validation and reconciliation logs manually.
- **Backend capability:** `POST /api/v1/investigations/` (`gather_investigation_evidence` + `GeminiInvestigationService`).
- **Expected result:** Investigation created and tagged `Deterministic Fallback (No Live LLM)` when `GEMINI_API_KEY=""`.

### Step 11: Review Evidence & Recommendation
- **What you see:** Investigation card showing `target_id`, summary, and recommended remediation action; click **Open Investigation Workspace** (`/investigations`) for full markdown report and evidence references.
- **Business problem:** AI insights must be grounded in verifiable DB records rather than unverified hallucinations.
- **Backend capability:** `AIInvestigation.evidence_references_json`, `recommended_actions_json`.
- **Expected result:** Concrete facts and next steps tied to persisted records.

### Step 12: Generate & Download Executive PDF
- **What you see:** In Stage 6, click **Generate & Download Executive PDF**.
- **Business problem:** Leadership needs an audit-ready summary of data quality, reconciliation, critical findings, and investigations.
- **Backend capability:** `GET /api/v1/reports/pdf/executive-quality/` (`build_pdf_report`).
- **Expected result:** Browser downloads `executive-quality_report.pdf` containing real persisted metrics and the Synthetic Data Disclaimer; Stage 6 updates to `COMPLETED`.

---

## 3. Demo Safety Guarantees

- **Synthetic Organization:** `Northstar Global Enterprises` contains synthetic `@example.test` records only—zero real customer or PII data.
- **Oracle Live Gate:** `ORACLE_HCM_ALLOW_LIVE=false` blocks all live Oracle Fusion REST authentication.
- **Gemini AI Gate:** `GEMINI_API_KEY=""` disables external LLM calls; investigations run via `deterministic-evidence-analyzer` and are explicitly labeled as deterministic fallback.
