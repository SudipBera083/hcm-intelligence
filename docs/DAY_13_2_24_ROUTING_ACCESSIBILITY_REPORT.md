# Day 13.2.24 — URL Routing & Accessibility Engineering Report

**Date:** 2026-12-06  
**Branch:** `main`  
**Scope:** Frontend URL routing, protected routes, sidebar semantics, and accessibility engineering (`frontend/`); zero backend files modified.

---

## 1. Initial Architecture Assessment

Prior to this milestone:
- `frontend/package.json` had no routing library (`axios`, `lucide-react`, `recharts` only).
- `App.tsx` managed navigation via `useState<NavSection>("dashboard")`, preventing deep linking, bookmarking, and browser Back/Forward history.
- `SidebarLayout.tsx` used `<button>` elements without `aria-current="page"`, `aria-expanded`, or `focus-visible` rings.
- `ToastContext`, `LoadingState`, `EmptyState`, table `<th>` headers, and several form inputs lacked ARIA live regions, `role="alert"`, `scope="col"`, or accessible labels.

---

## 2. Routing Architecture & Dependency Decision

- **Decision:** Installed `react-router-dom` (React 19 compatible, 0 vulnerabilities).
- **Justification:** Implementing nested protected layouts, `<NavLink>` `aria-current="page"` semantics, `<Navigate replace />` redirects, `MemoryRouter` testability, and `BrowserRouter` history manually would be error-prone and non-standard.
- **Structure:** `App.tsx` exports `AppRoutes` (testable with `MemoryRouter`) and default `App` wrapping `<BrowserRouter>`, `<ThemeProvider>`, `<ToastProvider>`, and `<AuthProvider>`.

---

## 3. Route Mapping

| URL | Page Component | Access |
|---|---|---|
| `/login` | `LoginPage` | Public (authenticated users redirect to `/dashboard`) |
| `/` | Redirect -> `/dashboard` | Protected |
| `/dashboard` | `DashboardPage` | Protected |
| `/data-sources` | `DataSourcesPage` | Protected |
| `/employees` | `EmployeesPage` | Protected |
| `/analytics` | `ExecutiveAnalyticsPage` | Protected |
| `/validation` | `ValidationPage` | Protected |
| `/reconciliation` | `ReconciliationPage` | Protected |
| `/investigations` | `AIInvestigationPage` | Protected |
| `/monitoring` | `MonitoringPage` | Protected |
| `/reports` | `ReportsPage` | Protected |
| `*` | `NotFoundPage` | Protected (redirects to `/login` if unauthenticated) |

---

## 4. Authentication & Protected-Route Implementation

- `ProtectedLayout` reads `{ user, loading }` from `AuthContext`:
  - While `loading` is `true`, renders an accessible `role="status"` workspace loading indicator.
  - When `!user`, redirects to `/login` via `<Navigate to="/login" replace />`.
  - When authenticated, renders `<SidebarLayout><Suspense fallback={<LoadingState rows={6} />}><Outlet /></Suspense></SidebarLayout>`.
- `LoginRoute` redirects authenticated users to `/dashboard`.
- `AuthContext`, `apiClient`, `refreshPromise` deduplication, and `hcm:auth-expired` synchronization remain completely intact.

---

## 5. Sidebar Changes

- Replaced `<button>` navigation items with `react-router-dom` `<NavLink>` inside `<nav aria-label="Main navigation">`.
- Active route automatically receives `aria-current="page"`.
- Added `focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500` to nav links, Sign out, mobile toggle, and theme toggle buttons.
- Derived header `<h1>` title from `useLocation().pathname`; added `aria-expanded={mobileOpen}` on mobile menu toggle, `aria-label="Sign out"`, and `aria-hidden="true"` on decorative icons.

---

## 6. Accessibility Improvements

- **Notifications (`ToastContext.tsx`):** Added `aria-live="polite" aria-atomic="false"` container, `role="alert"` for error toasts (`role="status"` for info/success), and `aria-label="Dismiss notification"` on close buttons.
- **Loading & Empty States (`LoadingState.tsx`, `EmptyState.tsx`):** Added `role="status" aria-live="polite" aria-label="Loading content"` with `.sr-only` text; marked decorative icons `aria-hidden="true"`.
- **Tables (`ValidationPage.tsx`, `ReconciliationPage.tsx`, `MonitoringPage.tsx`, `EmployeesPage.tsx`):** Added `scope="col"` to all `<th>` column headers.
- **Forms (`ReconciliationPage.tsx`, `AIInvestigationPage.tsx`):** Added explicit `aria-label` attributes (`Source A`, `Source B`, `Investigation title`, `Employee ID`, `Issue type`, `Problem summary`).

---

## 7. Tests Added

- Updated `SidebarLayout.test.tsx` to verify `<nav aria-label="Main navigation">`, `<NavLink>` `aria-current="page"` transitions, theme toggle, and Sign out.
- Expanded `App.test.tsx` to **15 tests** covering:
  - Unauthenticated redirect to `/login` and `BrowserRouter` default render.
  - Authenticated `/login` redirect to `/dashboard`.
  - All 9 protected routes (`/dashboard`, `/data-sources`, `/employees`, `/analytics`, `/validation`, `/reconciliation`, `/investigations`, `/monitoring`, `/reports`).
  - Unknown route rendering `NotFoundPage` and navigating back to `/dashboard`.
  - Sidebar link navigation updating `aria-current="page"`.
  - Accessible form labels and `role="alert"` error toast announcement.

---

## 8. Before / After Architecture Comparison

- **Before:** State-based `useState<NavSection>` switching in `App.tsx`, no URL addresses, no 404 route, `<button>` sidebar items, minimal ARIA attributes.
- **After:** Full `react-router-dom` URL routing with `ProtectedLayout` / `LoginRoute` / `NotFoundPage`, semantic `<NavLink>` navigation with `aria-current="page"`, `aria-live` + `role="alert"` toasts, `scope="col"` table headers, and labeled form controls.

---

## 9. Bundle-Size Comparison

| Chunk | Day 13.2.23 | Day 13.2.24 |
| --- | ---: | ---: |
| `index-*.js` (includes `react-router-dom`) | 303.73 kB (gzip 97.97 kB) | **345.67 kB** (gzip 111.87 kB) |
| `ReportsPage-*.js` | 3.66 kB (gzip 1.50 kB) | **3.66 kB** (gzip 1.50 kB) |
| `ValidationPage-*.js` | 3.83 kB (gzip 1.39 kB) | **3.91 kB** (gzip 1.41 kB) |
| `ReconciliationPage-*.js` | 4.02 kB (gzip 1.39 kB) | **4.14 kB** (gzip 1.43 kB) |
| `AIInvestigationPage-*.js` | 6.31 kB (gzip 2.03 kB) | **6.43 kB** (gzip 2.06 kB) |
| `MonitoringPage-*.js` | 6.29 kB (gzip 1.82 kB) | **6.46 kB** (gzip 1.84 kB) |

All five module pages remain independently lazy-loaded.

---

## 10. Validation Results

| Check | Result |
| --- | --- |
| `npm run lint` | Passed (0 errors, 0 warnings) |
| `npx tsc --noEmit` | Passed (strict mode) |
| `npm test -- --run` | Passed (**19 files, 78 tests** passed) |
| `npm run build` | Passed (`tsc && vite build`, 436ms) |

---

## 11. Remaining Limitations

- All routing and accessibility checks were verified via Vitest + React Testing Library (`jsdom`); live browser screen-reader (NVDA/VoiceOver) and keyboard-only visual focus testing were not executed in this environment.
- Modal focus trapping (e.g., `EmployeesPage` detail modal) was not expanded beyond existing modal behavior.

---

## 12. Final Engineering Verdict

**A — URL-based routing, protected routes, and accessibility improvements completed with all 78 frontend tests passing and zero regressions.**
