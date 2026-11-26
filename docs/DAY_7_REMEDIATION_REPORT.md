# Day 7 — Security Remediation & Performance Engineering Report

**Project:** HCM Intelligence (`v0.5.0`)  
**Date:** 2026-11-26  
**Baseline:** Day 6 Security Audit (`docs/DAY_6_SECURITY_AUDIT.md`)

---

## 1. Vulnerabilities & Hardening Addressed

1. **Webhook SSRF Hardening (`backend/apps/integrations/webhooks.py`)**:
   - Added `_is_forbidden_ip()` checking IPv4/IPv6 private, loopback, link-local, unspecified (`0.0.0.0`, `::`), reserved, multicast, and **IPv4-mapped IPv6** (`::ffff:127.0.0.1`) addresses.
   - Added embedded-credential rejection (`user:pass@...`), IPv6 zone-ID stripping (`%eth0`), and `.internal` / `metadata.google.internal` blocking.
   - Re-runs `validate_webhook_url(endpoint.url)` inside `deliver_webhook()` immediately before `requests.post()` (mitigating TOCTOU).
   - Enforces `allow_redirects=False` and explicitly blocks HTTP `3xx` redirect responses as `FAILED`.
2. **JWT & Frontend Auth Security Review (`docs/SECURITY.md`)**:
   - Preserved `localStorage` JWT Bearer flow for SPA + REST compatibility while documenting the `HttpOnly` / `Secure` / `SameSite=Lax` cookie migration plan.
   - Added regression test verifying invalid/malformed JWT tokens are rejected with `401 Unauthorized`.
3. **Dependency Audit**:
   - `npm audit --audit-level=moderate`: **0 vulnerabilities**.
   - `pip-audit`: **Not installed** in `backend/.venv` (not executed).
   - `python-dateutil 2.9.0.post0`: Intentionally kept at `2.9.0.post0` because `celery 5.7.0` pins `python-dateutil==2.9.0.post0` (upgrading to `4.0.0` would break Celery's dependency requirement).

---

## 2. Remaining Security Limitations

- **DNS Rebinding**: Re-validating DNS immediately before `requests.post()` narrows the TOCTOU window, but full DNS-rebinding immunity in production requires an outbound egress proxy or IP-pinned HTTP adapter.
- **JWT in `localStorage`**: Remains susceptible if an XSS vulnerability were ever introduced; migrating refresh tokens to `HttpOnly` cookies is documented for Phase 6.
- **`drf_spectacular` Schema Warnings**: `W001`/`W002` warnings on custom `APIView`s remain non-blocking.

---

## 3. Performance Improvements & Query Reduction

1. **SQL-Aggregated Data Quality Scoring (`backend/apps/quality/services/scoring_engine.py`)**:
   - Replaced `list(Employee.objects.filter(...))` (O(N) memory) with a single SQL `aggregate()` (`Count("id", filter=Q(...))`) and two SQL `distinct().count()` queries.
   - Verified bit-for-bit identical scores via `test_sql_quality_score_consistency_on_mixed_dataset`.
2. **Eliminated N+1 Queries on `DataSourceViewSet` & `DashboardSummaryView`**:
   - `DataSourceViewSet.get_queryset()` now uses `Prefetch("executions", queryset=IntegrationExecution.objects.order_by("-created_at"), to_attr="_prefetched_executions")`, reducing `get_last_execution()` from **N queries to 1 prefetched query**.
   - `DashboardSummaryView` now fetches latest executions per source in **1 query** instead of **1 query per DataSource**.

---

## 4. Frontend Bundle Size Comparison

| Metric | Before (Day 6) | After (Day 7 `React.lazy` + `Suspense`) | Change |
| :--- | :--- | :--- | :--- |
| **Initial Entry JS (`index-*.js`)** | `797.21 kB` (`229.89 kB` gzip) | `302.54 kB` (`97.56 kB` gzip) | **-62.0%** |
| **Vite Chunk Size Warning** | Present (`> 500 kB`) | **None** | Eliminated |
| **Route Chunks** | Monolithic | Split (`DashboardPage` 7.86 kB, `DataSourcesPage` 8.52 kB, `EmployeesPage` 9.50 kB, `ModulePages` 23.04 kB, `ExecutiveAnalyticsPage` 30.54 kB, `BarChart` 417.77 kB) | Lazy-loaded |

---

## 5. Tests Executed

- `python manage.py check`: **0 issues**
- `python manage.py makemigrations --check --dry-run`: **No changes detected**
- `python manage.py test`: **40 tests passed** in `19.588s` (added IPv6/IPv4-mapped/embedded-creds/redirect SSRF tests, invalid JWT `401` test, and SQL quality score consistency test)
- `npm test -- --run`: **1 test passed** (Vitest)
- `npm run build`: **Succeeded** (`tsc && vite build`, `2826 modules transformed`, `built in 459ms`)

---

## 6. Remaining Production Blockers

1. Provision **PostgreSQL** (`DB_ENGINE=postgresql`), **Redis + Celery Worker + Celery Beat**, and **HTTPS reverse proxy** (`DJANGO_DEBUG=False`).
2. Verify authorized live **Oracle Fusion HCM** (`ORACLE_HCM_ALLOW_LIVE=true`) and **Gemini AI** (`GEMINI_API_KEY`) credentials in staging.
3. Run load tests at 10k–100k employee scale against PostgreSQL.
