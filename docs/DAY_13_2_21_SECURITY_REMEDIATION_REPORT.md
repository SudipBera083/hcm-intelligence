# Day 13.2.21 — Security Remediation Report

**Date:** 2026-12-06  
**Branch:** `main`  
**Safety Posture:** `ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""` (isolated SQLite test database; no live external API calls)

---

## 1. Executive Summary

Day 13.2.21 remediated the three **Medium**-severity security findings identified in the Day 13.2.20 Architecture Quality and Maintainability Audit:
1. **CSV Formula Injection Protection:** Extracted CSV report generation into `apps/quality/services/export_service.py` with cell-level sanitization that neutralizes formula-triggering strings while preserving negative numeric values and legitimate HR data.
2. **Shared Redis Cache & Throttling:** Configured `CACHES` in `config/settings.py` via `build_cache_config()` to select Django's built-in `RedisCache` when a Redis URL is configured (or when running in non-eager Celery mode) while preserving `LocMemCache` fallback for isolated unit tests.
3. **JWT Session Security:** Reduced access-token lifetime from 8 hours to a configurable 30-minute default, enabled SimpleJWT refresh-token rotation and blacklisting (`rest_framework_simplejwt.token_blacklist`), added `POST /api/v1/auth/logout/`, and updated the frontend `apiClient` + `AuthContext` to deduplicate simultaneous 401 refreshes, persist rotated refresh tokens, and synchronize logout/expired state.

---

## 2. Security Issues Addressed

| Finding | Remediation |
| --- | --- |
| **CSV Formula Injection** | `sanitize_csv_cell()` prefixes untrusted strings starting with `=`, `+`, `-`, `@`, `\t`, `\r` (including after leading whitespace or ASCII control characters) with `'` across all 4 CSV export types (`employees`, `validations`, `reconciliations`, `executions`). |
| **Per-Process Throttle State** | `build_cache_config()` configures `django.core.cache.backends.redis.RedisCache` for DRF throttling when Redis is configured/active, with `LocMemCache` fallback for isolated tests. |
| **Long-Lived Access JWT & Unsynchronized Refresh** | `ACCESS_TOKEN_LIFETIME` reduced to 30 minutes (`JWT_ACCESS_TOKEN_MINUTES`); `ROTATE_REFRESH_TOKENS=True` and `BLACKLIST_AFTER_ROTATION=True` enabled; `LogoutView` blacklists refresh tokens; frontend deduplicates concurrent 401 refreshes and emits `hcm:auth-expired` to `AuthContext`. |

---

## 3. Files Modified & Added

### Added
- `backend/apps/quality/services/export_service.py`
- `backend/apps/quality/tests_export_security.py`
- `docs/DAY_13_2_21_SECURITY_REMEDIATION_REPORT.md`

### Modified
- `backend/apps/quality/views.py` (`ReportExportView` delegates to `build_csv_export_response`)
- `backend/config/settings.py` (`token_blacklist` app, `JWT_ACCESS_TOKEN_MINUTES` / `SIMPLE_JWT` rotation/blacklist, `build_cache_config` / `CACHES`)
- `backend/apps/accounts/views.py` (`LogoutView`)
- `backend/apps/accounts/urls.py` (`logout/` route)
- `backend/apps/accounts/tests_security.py` (cache config, throttling, JWT lifetime/rotation/blacklist/logout tests)
- `frontend/src/api/client.ts` (concurrent refresh deduplication, rotated refresh persistence, `AUTH_EXPIRED_EVENT`)
- `frontend/src/context/AuthContext.tsx` (`AUTH_EXPIRED_EVENT` listener, `/auth/logout/` call on logout)
- `frontend/src/api/client.test.ts` (concurrent 401 refresh + rotated refresh + auth-expired event tests)
- `frontend/src/context/AuthContext.test.tsx` (`AUTH_EXPIRED_EVENT` state synchronization test)

---

## 4. Implementation Details

1. **CSV Export Service (`backend/apps/quality/services/export_service.py`):**
   - Numeric types (`int`, `float`, `Decimal`, excluding `bool`) bypass string prefixing so negative values (e.g., `Decimal("-5000.00")`) remain numeric.
   - Untrusted strings are checked for leading `=`, `+`, `-`, `@`, `\t`, `\r` as well as `=`, `+`, `-`, `@` after any leading whitespace or ASCII control characters (`< 32` or `127`).
   - All 4 report types use `.iterator(chunk_size=1000)` and preserve existing headers, filenames, and `404` behavior on unknown report types.

2. **Redis Cache & Throttling (`backend/config/settings.py`):**
   - `build_cache_config()` checks `REDIS_CACHE_URL` / `REDIS_URL`, or `CELERY_BROKER_URL` when `CELERY_TASK_ALWAYS_EAGER` is false, selecting `django.core.cache.backends.redis.RedisCache` for `redis://`/`rediss://` URLs and `LocMemCache` otherwise.
   - Existing DRF throttle rates (`100/minute` anon, `1000/minute` user) are preserved without exposing Redis credentials.

3. **JWT Session Lifecycle (`settings.py`, `accounts/views.py`, `client.ts`, `AuthContext.tsx`):**
   - `SIMPLE_JWT`: 30-minute access lifetime, 7-day refresh lifetime, `ROTATE_REFRESH_TOKENS=True`, `BLACKLIST_AFTER_ROTATION=True`.
   - `LogoutView` validates and blacklists the submitted refresh token without echoing token values in responses.
   - `apiClient` shares a single in-flight `refreshPromise` across simultaneous 401 responses, updates `hcm_refresh_token` on rotation, and clears tokens + dispatches `hcm:auth-expired` on failure.

---

## 5. Tests Added

- **Backend (`apps/quality/tests_export_security.py`):** 2 new test methods verifying `sanitize_csv_cell` (triggers, whitespace/control chars, negative numbers, legitimate text) and all 4 CSV export endpoints + 404 handling.
- **Backend (`apps/accounts/tests_security.py`):** 3 new test methods verifying `build_cache_config` (Redis vs `LocMemCache`), DRF `AnonRateThrottle` enforcement (`429`), and JWT 30-minute lifetime, expiry, rotation, blacklist reuse rejection, logout blacklisting, and secret-free error responses.
- **Frontend (`client.test.ts`, `AuthContext.test.tsx`):** 3 new tests verifying simultaneous 401 refresh deduplication + rotated refresh storage, simultaneous failed refresh `AUTH_EXPIRED_EVENT` emission, and `AuthContext` state reset on `AUTH_EXPIRED_EVENT`.

---

## 6. Test Results

- `ruff check .`: Passed (`All checks passed!`)
- `ruff format --check .`: Passed (`74 files already formatted`)
- `python manage.py check`: Passed (`0 silenced`)
- `python manage.py makemigrations --check --dry-run`: Passed (`No changes detected`)
- `python -m coverage run manage.py test`: Passed (**133 tests**: 132 passed, 1 skipped)
- `python -m coverage report --fail-under=85`: Passed (**93%** coverage)
- Frontend `npm run lint`: Passed
- Frontend `npm test -- --run`: Passed (13 files, **55 tests** passed)
- Frontend `npm run build`: Passed (`tsc && vite build`)

---

## 7. Coverage Comparison

| Metric | Baseline (Day 13.2.20) | Final (Day 13.2.21) |
| --- | ---: | ---: |
| Backend Tests | 128 (127 passed, 1 skipped) | **133** (132 passed, 1 skipped) |
| Backend Coverage | 93% (219 / 3,108 missed) | **93%** (216 / 3,173 missed) |
| `export_service.py` | N/A (new) | **100%** (0 / 61 missed) |
| `accounts/views.py` | 100% | **100%** (0 / 31 missed) |
| Frontend Tests | 52 passed | **55** passed |

---

## 8. Remaining Security Risks

- Tokens remain stored in browser `localStorage` (HttpOnly cookie migration was intentionally deferred as out of scope for this milestone).
- `ReportExportView` still buffers CSV output in `HttpResponse` rather than `StreamingHttpResponse` (performance/DoS concern at very large row counts).
- No live Redis server was run locally during this milestone; shared cross-worker rate limiting is verified via configuration unit tests and local `LocMemCache` throttle tests, while live Redis + Celery execution is exercised by `.github/workflows/infrastructure-integration.yml`.

---

## 9. Redis Verification Status

- **Locally verified:** `build_cache_config()` selects `django.core.cache.backends.redis.RedisCache` when `REDIS_CACHE_URL`/`REDIS_URL` or non-eager `CELERY_BROKER_URL` is configured, and falls back to `LocMemCache` for SQLite unit tests; `AnonRateThrottle` enforces `429 Too Many Requests` against Django's cache.
- **Not locally verified against live Redis:** Multi-worker shared rate limiting against a running Redis daemon was not executed in this local Windows SQLite session (tested in CI via `infrastructure-integration.yml`).

---

## 10. JWT Verification Status

- **Locally verified:** 30-minute access-token lifetime, expired access rejection (`401`), refresh-token rotation, blacklisting of rotated and logged-out refresh tokens, `LogoutView` validation without token leakage, and frontend concurrent 401 refresh deduplication + `AuthContext` synchronization (`hcm:auth-expired`).

---

## 11. Git Status

All pre-existing uncommitted modifications, deletions, untracked test/config files, reports, and logs were preserved untouched. No files were staged, committed, or pushed.

---

## 12. Final Engineering Verdict

**A — Security remediation completed and validated across backend and frontend.**
