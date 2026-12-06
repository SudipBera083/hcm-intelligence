# Day 13.2.23 — Frontend API Service Layer and Async Architecture Report

**Date:** 2026-12-06  
**Branch:** `main`  
**Scope:** Frontend-only API service layer, async hooks, type centralization, and page migration (`frontend/`); zero backend files modified.

---

## 1. Executive Summary

Day 13.2.23 decoupled all frontend API communication from React UI components. Five typed domain API modules (`auth.ts`, `employees.ts`, `integrations.ts`, `quality.ts`, `reports.ts`), two reusable async hooks (`useAsyncQuery.ts`, `useAsyncMutation.ts`), and centralized TypeScript contracts in `types/api.ts` were introduced. All nine pages and `AuthContext` were migrated with zero direct `apiClient` calls remaining outside `frontend/src/api/`, raising the frontend test suite from 55 to **64 passing tests** across **19 test files** while passing ESLint, strict TypeScript, and Vite production build checks.

---

## 2. Initial API Architecture Problems

- **Direct `apiClient` coupling:** 22+ direct `apiClient.get/post/patch` calls were scattered across `AuthContext.tsx` and all 9 pages.
- **Duplicated GET & `useEffect` boilerplate:** Pages repeated `let active = true; ... return () => { active = false; }` and duplicated initial `GET` logic inside both `useEffect()` and `load()` helpers (`DataSourcesPage`, `ValidationPage`, `ReconciliationPage`, `AIInvestigationPage`, `MonitoringPage`).
- **No `AbortController` cancellation or stale-response guard:** In-flight requests were not aborted on unmount or filter changes.
- **Missing initial-load error handlers:** `ValidationPage`, `ReconciliationPage`, and `AIInvestigationPage` lacked `.catch()` handlers on initial `GET` requests.
- **Local type duplication:** `ExecutiveAnalyticsPayload` was defined inline in `ExecutiveAnalyticsPage.tsx` instead of `types/api.ts`.

---

## 3. New API Service Modules

All modules reuse the shared `apiClient` instance (preserving JWT Bearer headers, 401 `refreshPromise` deduplication, and `hcm:auth-expired` handling):
- `frontend/src/api/auth.ts`: `login`, `register`, `fetchCurrentUser`, `refreshToken`, `logout`.
- `frontend/src/api/employees.ts`: `listEmployees`, `getEmployeeDetail`.
- `frontend/src/api/integrations.ts`: `listDataSources`, `createDataSource`, `testDataSourceConnection`, `syncDataSourceAsync`, `listIntegrationExecutions`, `retryIntegrationExecution`, `getMonitoringSummary`, `listBackgroundTasks`.
- `frontend/src/api/quality.ts`: `getDashboardSummary`, `getExecutiveAnalytics`, `listValidationResults`, `runValidationScan`, `updateValidationResultStatus`, `listReconciliationResults`, `listReconciliationJobs`, `runReconciliationJob`, `listInvestigations`, `createInvestigation`.
- `frontend/src/api/reports.ts`: `exportCsvReport`, `exportPdfReport`.

---

## 4. Async Hooks Design

- **`frontend/src/hooks/useAsyncQuery.ts`:**
  - Accepts `(queryFn: (signal: AbortSignal) => Promise<T>, deps, options)`.
  - Manages `{ data, loading, error, refetch }`, aborts prior `AbortController` on unmount or dependency change, ignores `AbortError`/`CanceledError`, and uses a monotonic `requestIdRef` so stale responses never overwrite newer data.
  - Supports `keepPreviousData` so filter updates and post-mutation `refetch()` calls refresh data without unmounting UI controls.
- **`frontend/src/hooks/useAsyncMutation.ts`:**
  - Accepts `(mutationFn: (...args: TArgs) => Promise<TResult>)`.
  - Manages `{ loading, error, execute, reset }` and uses an `inFlightRef` guard to prevent duplicate concurrent submissions while preserving typed arguments/returns and error propagation.

---

## 5. Pages & Context Migrated

- `AuthContext.tsx` (uses `api/auth.ts` + `AbortController`)
- `DashboardPage.tsx`
- `DataSourcesPage.tsx`
- `EmployeesPage.tsx`
- `ExecutiveAnalyticsPage.tsx`
- `ValidationPage.tsx`
- `ReconciliationPage.tsx`
- `AIInvestigationPage.tsx`
- `MonitoringPage.tsx`
- `ReportsPage.tsx`

---

## 6. Type Centralization

Moved `ExecutiveAnalyticsPayload` out of `ExecutiveAnalyticsPage.tsx` and centralized all request/response contracts in `frontend/src/types/api.ts`:
- `LoginRequest`, `LoginResponse`, `RegisterRequest`, `RegisterResponse`, `TokenRefreshResponse`
- `EmployeeListParams`
- `CreateDataSourcePayload`, `ConnectionTestResponse`, `AsyncSyncResponse`
- `ValidationScanResponse`, `UpdateValidationStatusPayload`
- `RunReconciliationPayload`, `RunReconciliationResponse`, `ReconciliationJobItem`
- `CreateInvestigationPayload`
- `ExecutiveAnalyticsParams`, `ExecutiveAnalyticsPayload`
- `CsvReportType`, `PdfReportType`

---

## 7. Authentication Compatibility

- `apiClient` (`frontend/src/api/client.ts`) was preserved untouched: Bearer header injection, `refreshPromise` deduplication for simultaneous 401s, rotated refresh token persistence, and `AUTH_EXPIRED_EVENT` synchronization with `AuthContext` remain intact and verified by all 8 `AuthContext` tests and 9 `client` tests.

---

## 8. Tests Added

- `frontend/src/api/services.test.ts` (4 tests): Verifies HTTP methods, endpoints, query params, payloads, `AbortSignal` forwarding, `Blob` handling, and error propagation across all 5 domain modules.
- `frontend/src/hooks/useAsyncHooks.test.tsx` (5 tests): Verifies `useAsyncQuery` loading/success/refetch, error + `onError`, unmount `AbortController` cancellation, stale-response prevention, and `useAsyncMutation` duplicate-submission prevention + error/reset handling.
- Updated `EmployeesPage.test.tsx` and `ExecutiveAnalyticsPage.test.tsx` `toHaveBeenCalledWith` assertions to `expect.objectContaining({ params: ... })` to account for `signal` forwarding.

---

## 9. Before / After Duplicated API Logic Assessment

- **Before:** 22+ direct `apiClient` calls across 10 UI/context files, 8 duplicated `useEffect` + `load()` fetch blocks, and 0 `AbortController` cancellations.
- **After:** **0** direct `apiClient` calls outside `frontend/src/api/`, 100% of data-fetching views backed by `useAsyncQuery` + `AbortController` (or explicit `AbortController` in `AuthContext`), and consistent `onError` toast/error handling across all pages.

---

## 10. Lint, TypeScript, Test, and Build Results

| Command | Result |
| --- | --- |
| `npm run lint` | Passed (0 errors, 0 warnings) |
| `npx tsc --noEmit` | Passed (strict mode) |
| `npm test -- --run` | Passed (**19 files, 64 tests** passed) |
| `npm run build` | Passed (`tsc && vite build`, 460ms; 5 independent page chunks preserved: `ReportsPage` 3.66 kB, `ValidationPage` 3.83 kB, `ReconciliationPage` 4.02 kB, `MonitoringPage` 6.29 kB, `AIInvestigationPage` 6.31 kB) |

---

## 11. Remaining Architectural Limitations

- Navigation in `App.tsx` still uses `useState<NavSection>` rather than URL-based routing.
- Data fetching is per-component without a cross-page normalized cache (intentional to avoid adding external query-library dependencies).
- Accessibility attributes (`aria-current="page"`, `scope="col"`, `aria-live`) remain minimal.

---

## 12. Git Status

Zero backend files were modified; all pre-existing uncommitted changes, reports, and logs were preserved; nothing was staged, committed, or pushed.

---

## 13. Final Engineering Verdict

**A — Frontend API service layer and async architecture completed with full validation and zero regressions.**
