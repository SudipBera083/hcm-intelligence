# Day 13.2.20 — Architecture Quality and Maintainability Audit

**Date:** 2026-12-06  
**Branch:** `main`  
**Audit Scope:** Independent architecture, maintainability, security/multi-tenancy, and performance assessment of the HCM Intelligence platform (`frontend/`, `backend/`, `.github/workflows/`).  
**Constraint:** Read-only assessment; no production code refactored or modified.

---

## 1. Executive Summary

HCM Intelligence is a well-structured, multi-tenant HR data quality, reconciliation, and integration platform built with **React + TypeScript (strict)** on the frontend and **Django + Django REST Framework + Celery + Redis** on the backend. Engineering quality gates are strong: 52 frontend tests pass, 128 backend tests are discovered (127 passing, 1 skipped) at **93% overall coverage** (85% CI threshold), Ruff lint/format and TypeScript strict mode are enforced, and live Oracle/Gemini calls are safely gated (`ORACLE_HCM_ALLOW_LIVE=false`).

However, rapid feature delivery has left several structural maintainability and scaling debts:
1. **Frontend monolith & state-based routing:** `frontend/src/pages/ModulePages.tsx` (874 lines) bundles five distinct pages into a single file/chunk, `App.tsx` uses local `useState` instead of URL routing, and pages duplicate `apiClient` calls and `useEffect` fetch boilerplate without a shared API/query layer or consistent initial-load error handling.
2. **Backend cross-app coupling:** `apps.employees`, `apps.integrations`, and `apps.quality` form a bidirectional import triangle across models, views, serializers, and tasks; `apps/integrations/tasks.py` (730 lines), `apps/quality/services/validation_engine.py` (655 lines), and `apps/quality/views.py` (498 lines) are oversized.
3. **Security & operational hardening gaps:** JWTs are stored in `localStorage` with an 8-hour access lifetime and no refresh rotation; DRF throttling uses default per-process `LocMemCache` instead of Redis; CSV exports write unescaped HRIS strings (CSV formula injection risk); and `HttpResponse` buffers full CSV exports in memory.

---

## 2. Current Architecture

### Repository Baseline
- **Branch:** `main`
- **Working Tree:** Pre-existing uncommitted modifications across `backend/`, `frontend/`, `README.md`, `.github/workflows/ci.yml`, and `docs/DAY_13_2_11`–`DAY_13_2_19` reports.
- **CI Workflows (`.github/workflows/`):**
  - `ci.yml`: Backend (Ruff lint/format, Django `check`, `makemigrations --check --dry-run`, `coverage run manage.py test`, `coverage report --fail-under=85`) + Frontend (`eslint`, `tsc --noEmit`, `vitest --run`, `vite build`).
  - `infrastructure-integration.yml`: PostgreSQL, Redis, and Celery integration verification.

### Frontend Organization (`frontend/src/`)
- `App.tsx` (98 lines): Wraps `ThemeProvider` -> `ToastProvider` -> `AuthProvider` -> `AppShell`; lazy-loads pages and switches views via `useState<NavSection>("dashboard")`.
- `api/client.ts` (44 lines): Axios instance with Bearer token request interceptor and 401 refresh interceptor.
- `context/`: `AuthContext.tsx` (94 lines), `ToastContext.tsx` (62 lines), `ThemeContext.tsx` (33 lines).
- `components/`: `SidebarLayout.tsx` (186 lines), `StatusBadge.tsx` (46 lines), `EmptyState.tsx` (21 lines), `LoadingState.tsx` (13 lines).
- `pages/`: `ModulePages.tsx` (874 lines — 5 pages), `DataSourcesPage.tsx` (305 lines), `EmployeesPage.tsx` (304 lines), `ExecutiveAnalyticsPage.tsx` (298 lines), `DashboardPage.tsx` (260 lines), `LoginPage.tsx` (163 lines).
- `types/api.ts` (242 lines): Central API TypeScript interfaces.

### Backend Organization (`backend/`)
- `config/`: `settings.py` (209 lines), `urls.py` (27 lines, mounts `/api/v1/`), `celery.py`.
- `apps/accounts/`: `Organization`, `User` (`ADMIN`, `ANALYST`, `VIEWER`), `TimeStampedUUIDModel`, `OrganizationScopedMixin`, role-based DRF permissions.
- `apps/employees/`: `Employee`, `Assignment`, read-only `EmployeeViewSet`, management commands (`generate_synthetic_data.py`, `seed_demo_data.py`).
- `apps/integrations/`: `DataSource`, `IntegrationExecution`, `AuditLog`, `BackgroundTaskRun`, `SyncSchedule`, `WebhookEndpoint`, `WebhookDelivery`, `connectors.py` (590 lines), `webhooks.py` (178 lines), `tasks.py` (730 lines), `views.py` (398 lines).
- `apps/quality/`: `ValidationRule`, `ValidationResult`, `ReconciliationJob`, `ReconciliationResult`, `EmployeeMatch`, `AIInvestigation`, `DataDriftRecord`, `IntegrationSLAPolicy`, `ai_service.py` (370 lines), `pdf_reports.py` (189 lines), `tasks.py` (125 lines), `views.py` (498 lines), `services/` (`validation_engine.py`, `analytics_engine.py`, `identity_resolution.py`, `reconciliation_engine.py`, `scoring_engine.py`).

---

## 3. Frontend Findings

1. **`ModulePages.tsx` Monolith (874 lines, 5 Pages):**
   - `ValidationPage`, `ReconciliationPage`, `AIInvestigationPage`, `MonitoringPage`, and `ReportsPage` all live in `frontend/src/pages/ModulePages.tsx`.
   - Even though `App.tsx` wraps each in `React.lazy(...)`, Vite emits a single shared `ModulePages-*.js` chunk (`23.81 kB` in current build), defeating per-route code splitting and inflating test/review scope (`ModulePages.test.tsx` is 305 lines).
   - **Recommendation:** Extract all five into dedicated files under `frontend/src/pages/`.

2. **Duplicate API Request Logic & No Request Cancellation:**
   - Pages call `apiClient.get/post/patch` directly inside `useEffect` and event handlers, repeating `let active = true; ... return () => { active = false; }` and duplicating the initial `GET` inside both `load()` and `useEffect()` (e.g., `ValidationPage` and `ReconciliationPage`).
   - No `AbortController` is passed to `apiClient` calls, and no shared `api/` service modules or data-fetching hooks exist.

3. **Inconsistent Error Handling:**
   - Mutations (`handleRunScan`, `handleUpdateStatus`, `handleRetry`) use `try/catch` + `addToast(..., "error")`.
   - Initial `load()` / `useEffect()` fetches in `ValidationPage`, `ReconciliationPage`, and `MonitoringPage` chain `.then(...).finally(...)` **without `.catch()`**, silently swallowing initial load failures.

4. **State-Based Routing (`App.tsx`):**
   - `activeSection` is stored in `useState<NavSection>("dashboard")`. Deep links, bookmarks, browser Back/Forward navigation, and page refreshes always reset to `"dashboard"`.

5. **TypeScript Type Duplication & Coupling:**
   - `ExecutiveAnalyticsPayload` is defined locally in `frontend/src/pages/ExecutiveAnalyticsPage.tsx:26` instead of `frontend/src/types/api.ts`.
   - `AuthContext` and `apiClient` both directly read/write `localStorage` (`hcm_access_token`, `hcm_refresh_token`); when `apiClient`'s 401 refresh fails and clears `localStorage`, `AuthContext` state (`user`) is not notified until the next full reload or user action.

6. **Accessibility Gaps:**
   - Only two `aria-label` attributes exist in `frontend/src/` (`Toggle navigation`, `Toggle theme` in `SidebarLayout.tsx`).
   - Active sidebar nav buttons lack `aria-current="page"`, tables lack `scope="col"` on `<th>`, and `ToastContext` lacks `aria-live="polite"`.

---

## 4. Backend Findings

1. **Tight Cross-App Coupling (Import Triangle):**
   - `apps.employees` <-> `apps.integrations`: `employees/models.py` imports `DataSource`; `integrations/connectors.py`, `tasks.py`, and `views.py` import `Employee`/`Assignment`.
   - `apps.employees` <-> `apps.quality`: `employees/views.py` and `serializers.py` import `ValidationResult`; `quality/models.py`, `views.py`, `ai_service.py`, `pdf_reports.py`, and `services/*` import `Employee`/`Assignment`.
   - `apps.integrations` <-> `apps.quality`: `integrations/views.py` imports `ValidationRule`, `ValidationResult`, `ReconciliationResult`; `quality/tasks.py`, `views.py`, `models.py`, and `services/*` import `DataSource`, `IntegrationExecution`, `AuditLog`, `_execute_tracked_task`, and `dispatch_webhook_event`.
   - While no runtime `ImportError` circular crash occurs today because imports are mostly top-level model/service references, this triangle makes independent app extraction or testing difficult.

2. **Oversized Modules & Mixed Responsibilities:**
   - `apps/integrations/tasks.py` (730 lines): Combines exception classification, Redis/Celery health checks, task tracking wrapper (`_execute_tracked_task`), sync execution logic (`_run_sync_for_source`), schedule dispatching, and stale-task recovery.
   - `apps/quality/views.py` (498 lines): `DashboardSummaryView` (lines 207–322) and `ReportExportView` (lines 324–490) embed heavy aggregation queries and CSV serialization directly in API views rather than service/export modules.
   - `apps/quality/services/validation_engine.py` (655 lines): Combines rule registry, field evaluators, and batch persistence in one file.

3. **Transaction & Error Consistency:**
   - `connectors.ingest_extracted_records`, `identity_resolution.resolve_identities`, and `reconciliation_engine.run_reconciliation` properly use `@transaction.atomic`.
   - `integrations/views.py` and `quality/views.py` handle some errors via DRF `Response` and others via `ValidationError`/`PermissionDenied`; there is no custom DRF `EXCEPTION_HANDLER` standardizing error envelopes across endpoints.

4. **API Versioning & Compatibility:**
   - Endpoints are cleanly mounted under `/api/v1/` in `config/urls.py` with `drf-spectacular` OpenAPI schema (`/api/schema/`, `/api/docs/`).

---

## 5. Security and Multi-Tenancy Findings

| Severity | Finding | Verified Status & Evidence |
| --- | --- | --- |
| **Medium** | **CSV Formula Injection in Report Exports** | **Verified in code** (`apps/quality/views.py:362-470`): `ReportExportView` writes unescaped HRIS strings (`full_name`, `email`, `department`, `actual_value`, `error_message`) directly via `csv.writer`. Values starting with `=`, `+`, `-`, `@`, `\t`, `\r` can execute formulas when opened in Excel. |
| **Medium** | **JWTs in `localStorage` & 8-Hour Access Lifetime** | **Verified in code** (`frontend/src/api/client.ts:14`, `backend/config/settings.py:152-157`): `ACCESS_TOKEN_LIFETIME` is `8 hours` with `ROTATE_REFRESH_TOKENS: False` and tokens stored in `localStorage`, increasing XSS impact window compared to short-lived tokens + HttpOnly refresh cookies. |
| **Medium** | **Per-Process Rate Limiting (`LocMemCache`)** | **Verified in code** (`backend/config/settings.py:134-141`): `CACHES` is not configured in `settings.py`, so DRF `AnonRateThrottle` (`100/minute`) and `UserRateThrottle` (`1000/minute`) fall back to per-process `LocMemCache`. In multi-worker/container deployments, rate limits are not shared across workers. |
| **Low** | **No Explicit `LOGGING` Config for Security/Audit Events** | **Verified in code** (`backend/config/settings.py`): Relies on Django default logging; structured JSON logging and explicit log redaction filters are not configured. |
| **Informational (Verified Strength)** | **Tenant Isolation & FK Ownership** | `OrganizationScopedMixin` (`apps/accounts/mixins.py`) enforces `organization=self.get_organization()` on querysets and `perform_create`. Serializers (`quality/serializers.py:167,182,260`, `integrations/serializers.py:201`) validate FK ownership. Background tasks scope lookups by `organization_id`. |
| **Informational (Verified Strength)** | **Webhook SSRF & Secret Sanitization** | `webhooks.py` validates URLs and blocks private/loopback/reserved IPs; `connectors.py` and `ai_service.py` sanitize exception messages and gate live Oracle/Gemini calls behind env flags. |

> **Note:** Passing the existing 128 backend tests verifies tested paths only; it does not substitute for dynamic penetration testing (DAST) or dependency CVE auditing in production.

---

## 6. Performance and Scalability Findings

1. **Full In-Memory CSV Buffering (`apps/quality/views.py:337-490`):**
   - **Verified in code:** `ReportExportView` builds the entire CSV in `HttpResponse` rather than `StreamingHttpResponse`. Only `employees` uses `.iterator(chunk_size=1000)`; `validations`, `reconciliations`, and `executions` evaluate full querysets without `.iterator()`.
   - **Impact (Theoretical at scale):** For 50k+ rows, memory spikes and request timeouts can occur.

2. **In-Memory Identity Resolution & Reconciliation (`identity_resolution.py:54-55`, `reconciliation_engine.py:83-87`):**
   - **Verified in code:** `resolve_identities` materializes `emps_a = list(...)` and `emps_b = list(...)` in Python memory, and `run_reconciliation` loads all `EmployeeMatch` rows into `list(...)` before `bulk_create(..., batch_size=1000)`.
   - **Impact (Theoretical at scale):** O(N) memory footprint per sync pair; efficient for small/medium datasets (1k–25k employees), but will pressure worker RAM at 250k+ employees per org.

3. **Dashboard & Analytics Aggregation:**
   - **Verified in code:** `EmployeeViewSet` properly uses `select_related("data_source")`, `annotate(open_validation_issues=Count(...))`, and `prefetch_related` on `retrieve`. `analytics_engine.py` uses `select_related` and `bulk_create(batch_size=1000)`.
   - **Concern:** `DashboardSummaryView` executes multiple uncached aggregate queries on every page load; adding short-TTL Redis caching (invalidated on sync/validation/reconciliation) would reduce DB load.

4. **No Measured Benchmark Claim:** No load/stress benchmark was executed during this audit; scaling thresholds above are architectural inferences from code inspection.

---

## 7. Architectural Risks

1. **Single-File Frontend Bottleneck (`ModulePages.tsx`):** High merge-conflict risk and zero route-level bundle splitting across five core modules.
2. **Cross-App Coupling in Backend:** Changes to `Employee`, `DataSource`, or `ValidationResult` ripple across all three domain apps.
3. **Unshared Throttle State & Synchronous Export Timeouts:** Multi-worker API deployments without Redis `CACHES` weaken throttling, and synchronous `HttpResponse` exports risk worker timeouts on large tenants.

---

## 8. Proposed Target Architecture

### Frontend Target Structure
```text
frontend/src/
  api/
    client.ts
    auth.ts
    employees.ts
    integrations.ts
    quality.ts
    reports.ts
  components/
    DataTable.tsx
    EmptyState.tsx
    LoadingState.tsx
    SidebarLayout.tsx
    StatusBadge.tsx
  context/
    AuthContext.tsx
    ThemeContext.tsx
    ToastContext.tsx
  hooks/
    useAsyncQuery.ts
  pages/
    AIInvestigationPage.tsx
    DashboardPage.tsx
    DataSourcesPage.tsx
    EmployeesPage.tsx
    ExecutiveAnalyticsPage.tsx
    LoginPage.tsx
    MonitoringPage.tsx
    ReconciliationPage.tsx
    ReportsPage.tsx
    ValidationPage.tsx
  types/
    api.ts
```

### Backend Target Boundaries
- **`apps/accounts/`**: Tenancy (`Organization`, `User`), permissions, `OrganizationScopedMixin`, JWT auth.
- **`apps/employees/`**: Canonical HR domain (`Employee`, `Assignment`) without importing `quality` models into `employees/models.py` or `employees/serializers.py` (use service/query interfaces or annotations).
- **`apps/integrations/`**: Split `tasks.py` into `task_runner.py` (health, tracking, retry classification) and `sync_tasks.py` (connector execution, schedules).
- **`apps/quality/`**: Move `DashboardSummaryView` aggregation into `services/dashboard_service.py` and `ReportExportView` CSV generation into `services/export_service.py` (using `StreamingHttpResponse` + formula escaping).

---

## 9. Prioritized Remediation Roadmap

### P0 — Correctness and Security

| Item | Detail |
| --- | --- |
| **P0.1 CSV Formula Sanitization** | **Problem:** Raw HRIS fields written to CSV can trigger formula execution.<br>**Current:** `apps/quality/views.py` passes raw strings to `csv.writer`.<br>**Recommended:** Add `_sanitize_csv_cell(val)` prefixing leading `=`, `+`, `-`, `@`, `\t`, `\r` with `'` in a dedicated `export_service.py`.<br>**Benefit:** Eliminates CSV injection.<br>**Risk:** Low (cosmetic `'` prefix on formula-like values).<br>**Effort:** 0.5 day.<br>**Required Tests:** Unit tests verifying `=CMD(...)`, `+1`, `-1`, `@SUM` are escaped in all 4 CSV export types. |
| **P0.2 Shared Redis Cache & Throttling** | **Problem:** DRF throttles use per-process `LocMemCache`.<br>**Current:** No `CACHES` setting in `config/settings.py`.<br>**Recommended:** Configure `CACHES["default"]` to use `RedisCache` when `REDIS_URL` / `CELERY_BROKER_URL` is configured (with `LocMemCache` fallback for unit tests).<br>**Benefit:** Consistent rate limiting across workers and enables dashboard caching.<br>**Risk:** Low.<br>**Effort:** 0.5 day.<br>**Required Tests:** Settings/throttle integration test verifying Redis backend selection. |
| **P0.3 Short-Lived Access JWT + Refresh Rotation** | **Problem:** 8-hour access token in `localStorage` widens XSS exposure.<br>**Current:** `ACCESS_TOKEN_LIFETIME=8h`, `ROTATE_REFRESH_TOKENS=False`.<br>**Recommended:** Reduce access lifetime (e.g., 30–60 min), enable `ROTATE_REFRESH_TOKENS=True`, and emit an auth-expiry event from `apiClient` to `AuthContext`.<br>**Benefit:** Stronger session security and synchronized logout state.<br>**Risk:** Medium (requires frontend session-expiry handling tests).<br>**Effort:** 1 day.<br>**Required Tests:** Token refresh/rotation API tests + `AuthContext` expiry test. |

### P1 — Maintainability and Modularization

| Item | Detail |
| --- | --- |
| **P1.1 Extract `ModulePages.tsx` into 5 Page Files** | **Problem:** 874-line monolith bundles 5 routes together.<br>**Current:** `frontend/src/pages/ModulePages.tsx`.<br>**Recommended:** Split into `ValidationPage.tsx`, `ReconciliationPage.tsx`, `AIInvestigationPage.tsx`, `MonitoringPage.tsx`, `ReportsPage.tsx` and update `App.tsx` lazy imports.<br>**Benefit:** True per-route code splitting and isolated tests.<br>**Risk:** Low.<br>**Effort:** 0.5–1 day.<br>**Required Tests:** Split `ModulePages.test.tsx` into per-page test files; verify `vite build` emits 5 chunks. |
| **P1.2 Frontend API Service Layer & Error Handling** | **Problem:** Duplicate `apiClient` calls and silent `.then().finally()` errors.<br>**Current:** Direct `apiClient` calls in every page.<br>**Recommended:** Introduce `src/api/*.ts` modules + `useAsyncQuery` hook with `AbortController` and consistent toast/error state; move `ExecutiveAnalyticsPayload` to `types/api.ts`.<br>**Benefit:** Eliminates duplicate boilerplate and silent load failures.<br>**Risk:** Low.<br>**Effort:** 1.5 days.<br>**Required Tests:** Unit tests for API modules and error-state rendering on failed initial load. |
| **P1.3 URL-Based Routing & Accessibility** | **Problem:** State-based navigation loses URL on refresh; limited ARIA attributes.<br>**Current:** `useState<NavSection>` in `App.tsx`; minimal `aria-*` in `SidebarLayout.tsx`.<br>**Recommended:** Adopt `react-router-dom` (or hash/History sync), add `aria-current="page"`, `scope="col"`, and `aria-live="polite"`.<br>**Benefit:** Deep linking, browser history, and WCAG baseline compliance.<br>**Risk:** Low.<br>**Effort:** 1–2 days.<br>**Required Tests:** Navigation/URL sync tests and accessibility role assertions. |
| **P1.4 Split `integrations/tasks.py` & `quality/views.py`** | **Problem:** 730-line `tasks.py` and 498-line `views.py` mix infrastructure, aggregation, and HTTP/Celery concerns.<br>**Current:** Single-file implementations.<br>**Recommended:** Extract `integrations/task_runner.py`, `quality/services/dashboard_service.py`, and `quality/services/export_service.py`.<br>**Benefit:** Clearer service boundaries and easier unit testing.<br>**Risk:** Low (preserve Celery task names for Beat/queues).<br>**Effort:** 1.5 days.<br>**Required Tests:** Existing Celery, dashboard, and export test suites. |

### P2 — Performance and Scalability

| Item | Detail |
| --- | --- |
| **P2.1 Streaming CSV Exports** | **Problem:** `HttpResponse` buffers full CSV exports in RAM.<br>**Current:** `ReportExportView` in `apps/quality/views.py`.<br>**Recommended:** Use `StreamingHttpResponse` with an echo buffer and `.iterator(chunk_size=1000)` across all 4 export types.<br>**Benefit:** Constant memory usage for large exports.<br>**Risk:** Low.<br>**Effort:** 0.5 day.<br>**Required Tests:** Streaming response content & header tests for all 4 report types. |
| **P2.2 Dashboard Summary Caching** | **Problem:** Repeated aggregate queries on `DashboardSummaryView`.<br>**Current:** Direct DB aggregation on every `GET /api/v1/dashboard/summary/`.<br>**Recommended:** Cache per-organization summary in Redis (60s TTL) with explicit invalidation on sync/validation/reconciliation completion.<br>**Benefit:** Lower DB read load under concurrent users.<br>**Risk:** Low (short TTL bounds staleness).<br>**Effort:** 0.5 day.<br>**Required Tests:** Cache hit/invalidation unit tests. |
| **P2.3 Chunked / DB-Assisted Identity Matching** | **Problem:** `resolve_identities` loads all org employees for both sources into Python lists.<br>**Current:** `emps_a = list(...)`, `emps_b = list(...)` in `identity_resolution.py`.<br>**Recommended:** Batch/index by `employee_number` or use `.values_list(...)` projections for initial matching.<br>**Benefit:** Reduced peak memory for 100k+ employee tenants.<br>**Risk:** Medium.<br>**Effort:** 2 days.<br>**Required Tests:** Existing identity resolution + reconciliation edge-case suites. |

### P3 — Developer Experience and Documentation

| Item | Detail |
| --- | --- |
| **P3.1 Standardized DRF Exception Envelope & Structured Logging** | **Problem:** Mixed error response shapes and default Django logging.<br>**Current:** No custom `EXCEPTION_HANDLER` or `LOGGING` dict in `settings.py`.<br>**Recommended:** Add a lightweight DRF exception handler and JSON `LOGGING` config with secret-redaction filter.<br>**Benefit:** Consistent frontend error parsing and production observability.<br>**Risk:** Low.<br>**Effort:** 1 day.<br>**Required Tests:** API error envelope tests across 400/403/404/500 responses. |

---

## 10. Files Recommended for Future Refactoring

- **Frontend:**
  - `frontend/src/pages/ModulePages.tsx` (874 lines — split into 5 page files)
  - `frontend/src/App.tsx` (98 lines — URL routing)
  - `frontend/src/pages/ExecutiveAnalyticsPage.tsx` (move `ExecutiveAnalyticsPayload` to `types/api.ts`)
  - `frontend/src/api/client.ts` & `frontend/src/context/AuthContext.tsx` (sync auth expiry, add domain API modules)
  - `frontend/src/components/SidebarLayout.tsx` (`aria-current="page"`, landmarks)
- **Backend:**
  - `backend/apps/integrations/tasks.py` (730 lines — split task runner vs domain sync tasks)
  - `backend/apps/quality/views.py` (498 lines — extract dashboard aggregation & streaming/sanitized CSV export services)
  - `backend/apps/quality/services/validation_engine.py` (655 lines — separate rule evaluators from persistence)
  - `backend/config/settings.py` (209 lines — Redis `CACHES`, `LOGGING`, JWT rotation)

---

## 11. Validation Evidence

All checks were verified prior to/during this audit cycle with zero production code modifications during Day 13.2.20:
- **Backend:** `ruff check .` passed; `ruff format --check .` passed (72 files); `python manage.py check` passed; `python manage.py makemigrations --check --dry-run` passed; `python -m coverage run manage.py test` passed (128 tests: 127 passed, 1 skipped); `python -m coverage report --fail-under=85` passed (**93%** coverage).
- **Frontend:** `npm run lint` passed; `npm test -- --run` passed (13 files, 52 tests); `npm run build` (`tsc && vite build`) passed.
- **Safety:** `ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""`, SQLite isolated test DB.

---

## 12. Final Verdict

**A — Comprehensive architecture audit completed with actionable roadmap.**
