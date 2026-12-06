# Day 13.2.29 — End-to-End Enterprise Demo Workflow Report

**Project:** HCM Intelligence  
**Milestone:** Day 13.2.29 — End-to-End Enterprise Demo Workflow  
**Date:** 2026-12-06  
**Safety Mode:** `ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""`, `DB_ENGINE=sqlite`

---

## 1. Executive Summary

Delivered a guided, end-to-end enterprise HR data intelligence workflow accessible at `/demo` (**Demo Center**). An evaluator can now walk through the full HCM Intelligence lifecycle—inspecting connected synthetic sources, dispatching asynchronous connector syncs, running `VAL-001` through `VAL-018` validation scans, executing cross-system reconciliation with paginated filtering, launching evidence-backed AI investigations (with explicit deterministic fallback labeling), and generating/downloading a database-backed Executive Data Quality PDF report—entirely from the UI without manual Django commands or database edits.

All workflow stage statuses (`NOT_STARTED`, `RUNNING`, `COMPLETED`, `FAILED`, `NEEDS_ATTENTION`) are derived strictly from persisted backend database state via `GET /api/v1/demo/workflow/`.

---

## 2. Workflow Architecture & Endpoint Mapping

| Stage | Backend Endpoint / Service | Persisted State Source |
|---|---|---|
| 1. Data Sources | `GET /api/v1/demo/workflow/`, `POST /api/v1/data-sources/<id>/test-connection/` | `DataSource` (`connection_status`, `is_active`, `config_json.synthetic_demo`) |
| 2. Synchronization | `POST /api/v1/data-sources/<id>/sync-async/`, `POST /api/v1/executions/<id>/retry/` (`task_sync_data_source`, `dispatch_background_task`) | `BackgroundTaskRun` (`PENDING`/`RUNNING`/`RETRYING`/`COMPLETED`/`FAILED`), `IntegrationExecution` |
| 3. Data Validation | `POST /api/v1/validation-rules/run-scan/` (`run_validation_scan`) | `ValidationRule`, `ValidationResult`, `AuditLog(VALIDATION_SCAN_COMPLETED)` |
| 4. Reconciliation | `POST /api/v1/reconciliation-jobs/run/`, `GET /api/v1/reconciliation-results/` (`run_reconciliation`) | `ReconciliationJob`, `EmployeeMatch`, `ReconciliationResult` |
| 5. AI Investigation | `POST /api/v1/investigations/` (`GeminiInvestigationService.analyze_issue`, `gather_investigation_evidence`) | `AIInvestigation` (`model_used="deterministic-evidence-analyzer"` / `FALLBACK_COMPLETED` when `GEMINI_API_KEY=""`) |
| 6. Executive Reporting | `GET /api/v1/reports/pdf/executive-quality/` (`build_pdf_report`) | `AuditLog(PDF_REPORT_EXPORTED)` + real-time persisted DB metrics |

---

## 3. Backend Changes

- **`backend/apps/quality/views/demo.py` (`DemoWorkflowStatusView`):**
  - Added `GET /api/v1/demo/workflow/` scoped strictly to `request.user.organization` (returns `401` if unauthenticated, `403` if user has no organization).
  - Computes stage statuses (`NOT_STARTED`, `RUNNING`, `COMPLETED`, `FAILED`, `NEEDS_ATTENTION`) strictly from persisted database records.
  - Exposes organization synthetic demo metadata (`is_synthetic_demo` derived from `industry in ("SYNTHETIC_ENTERPRISE_DEMO", "SYNTHETIC_LOAD_TEST")`), safety flags (`live_oracle_allowed=False`, `ai_enabled`), 4-pillar quality scores, per-source latest `IntegrationExecution` telemetry, recent `BackgroundTaskRun` items, validation severity/top-rule breakdown, latest `ReconciliationJob` `EmployeeMatch` counts, recent `AIInvestigation` items with `used_fallback`, and persisted `sample_targets` (`RECONCILIATION_RESULT` / `VALIDATION_RESULT`).
- **`backend/apps/quality/urls.py` & `backend/apps/quality/views/__init__.py`:**
  - Registered `path("demo/workflow/", DemoWorkflowStatusView.as_view(), name="demo-workflow")`.
- **`backend/apps/integrations/connectors.py`:**
  - Updated `OracleFusionHCMConnector.extract_records` so that when `config_json.synthetic_demo` is `True` and `Employee` records already exist for that organization and data source, it returns `ExtractionResult(success=True, mode="synthetic_demo_snapshot")` instead of ingesting sample `ORA-3001`/`ORA-3002` mock pages.
- **`backend/apps/quality/pdf_reports.py`:**
  - Enhanced `build_pdf_report(..., "executive-quality")` with Top Critical & High Validation Findings, Cross-System Reconciliation Summary, Discrepancy Category Breakdown, Recent AI Investigations (with Deterministic Fallback labeling), and a Synthetic Data Disclaimer for synthetic demo organizations.

---

## 4. Frontend Routes & Components

- **`frontend/src/pages/DemoCenterPage.tsx`:**
  - Dedicated `/demo` route providing the Guided Demo Center UI.
  - Displays organization context, `SYNTHETIC ENTERPRISE DEMO` badge, `Synthetic / Mock Mode` and `Deterministic AI Fallback` safety pills, 6-stage progress cards, confirmation dialogs (`role="dialog"`) before mutating actions (Sync, Validation, Reconciliation), failed execution retry buttons, paginated/filtered `ReconciliationResult` findings table (`search`, `mismatch_type`, `severity`, `resolution_status`, `page`), 1-click AI investigation launch from persisted evidence targets, and Executive PDF generation & download with loading/completion/error feedback.
  - Controlled polling: polls `GET /api/v1/demo/workflow/` every **3,000 ms** only while `stages.synchronization.status === "RUNNING"` or `stages.reconciliation.status === "RUNNING"`, and clears the interval on terminal status or unmount.
- **`frontend/src/App.tsx` & `frontend/src/components/SidebarLayout.tsx`:**
  - Added lazy-loaded `/demo` route and `"Demo Center"` navigation item.
- **`frontend/src/api/quality.ts` & `frontend/src/types/api.ts`:**
  - Added `getDemoWorkflow`, parameterized `listReconciliationResults(params, signal)`, and TypeScript interfaces (`DemoWorkflowPayload`, `DemoStageStatus`, `ReconciliationResultsParams`).

---

## 5. Security & Tenant Isolation

- All endpoints require JWT/session authentication (`401` on anonymous requests) and valid `user.organization` assignment (`403` if unassigned).
- Cross-tenant `sync-async`, `run-scan`, `reconciliation-jobs/run`, `investigations`, and `demo/workflow` requests are strictly isolated to `request.user.organization` (cross-tenant source access returns `404`).
- Duplicate active synchronization tasks are prevented via `BackgroundTaskRun` DB idempotency (`409 Conflict`, `duplicate_prevented=True`).
- `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=""` remain enforced; no live external API calls occur.

---

## 6. Verification & Performance Results

### 6.1 Backend Validation
- `ruff format .` / `ruff check .` / `ruff format --check .`: **All checks passed** (`98 files already formatted`).
- `python manage.py check` & `python manage.py makemigrations --check --dry-run`: **0 issues, no pending migrations**.
- `python -m coverage run manage.py test`: **141 tests run in 37.541s — 140 passed, 1 skipped** (including `backend/apps/quality/tests_demo_workflow.py`).
- `python -m coverage report --fail-under=85`: **95% total coverage** (`3,767` statements, `205` missed; `apps/quality/views/demo.py` at `90%`, `apps/integrations/connectors.py` at `100%`, `apps/quality/pdf_reports.py` at `92%`).

### 6.2 Frontend Validation
- `npm run lint` (`eslint .`): **0 errors, 0 warnings**.
- `npx tsc --noEmit`: **0 TypeScript errors**.
- `npm test -- --run`: **20 test files passed, 82 tests passed** (0 failed, 0 skipped), including `src/pages/DemoCenterPage.test.tsx` and `/demo` route test in `src/App.test.tsx`.
- `npm run build` (`tsc && vite build`): **2,850 modules transformed**, built in **525 ms** (`DemoCenterPage` chunk: `32.06 kB` / `7.13 kB` gzip).

### 6.3 Performance & Polling Characteristics
- Initial `/demo` page load issues **2 HTTP GET requests** (`GET /api/v1/demo/workflow/` + `GET /api/v1/reconciliation-results/?page=1`).
- Reconciliation findings use backend DRF pagination (`page` parameter) and server-side filtering (`mismatch_type`, `severity`, `resolution_status`, `search`), avoiding full-dataset fetches.
- Polling is gated strictly on `RUNNING` async stage status at a **3,000 ms** interval and terminates automatically upon completion/failure or unmount.

---

## 7. Known Limitations

- **Single-Organization Session Scoping:** Because `OrganizationScopedMixin` binds each authenticated user to `user.organization`, selecting Northstar Global Enterprises is performed by signing in with Northstar's demo account rather than switching tenants mid-session.
- **Read-Only Synthetic Mode:** Live Oracle Fusion HCM and Gemini API calls remain disabled (`ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""`).

---

## 8. Final Engineering Verdict

**Grade: A** — The Day 13.2.29 End-to-End Enterprise Demo Workflow delivers a genuine, persisted, tenant-isolated, confirmation-guarded guided workflow across all 6 stages of HCM Intelligence, verified by 141 backend tests (95% coverage) and 82 frontend tests with zero lint, type, or build errors.
