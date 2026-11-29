# Day 13.2.5 — Intelligent Celery Task Failure Classification Report

**Date:** 2026-11-27  
**Baseline:** `main` (`c41bc6dca16ed883a7a17638a1433aa64b3abea8`)  
**Status:** **`READY FOR INDEPENDENT REVIEW`** (uncommitted and unpushed)

---

## 1. Problem Statement & Previous Retry Behavior

Previously, `_execute_tracked_task()` in `backend/apps/integrations/tasks.py` treated **every** `Exception` identically: retrying up to `task_run.max_retries` (`3`) with `countdown=2`. Consequently, permanent errors such as `DataSource.DoesNotExist` (missing/deleted or cross-tenant `DataSource`) or invalid task identifiers wasted 3 worker retry attempts before reaching `FAILED`.

---

## 2. Exception Classification Matrix (`classify_task_exception`)

| Exception Type | Classification | Label | Retry? | Rationale |
|---|---|---|---|---|
| `PermanentTaskError` / `InvalidTaskConfigurationError` | **Permanent** | `PERMANENT_TASK_CONFIGURATION` | **No** (`retry_count=0`) | Invalid/missing task parameters or unsupported `source_type` cannot succeed on retry. |
| `ObjectDoesNotExist` (`DataSource.DoesNotExist`, etc.) | **Permanent** | `PERMANENT_MISSING_RESOURCE` | **No** (`retry_count=0`) | Missing or cross-tenant DB record will not appear by retrying. |
| `django.core.exceptions.ValidationError` | **Permanent** | `PERMANENT_INVALID_VALUE` | **No** (`retry_count=0`) | Malformed UUID/field validation errors raised by Django ORM (e.g. `UUIDField`) are deterministic. |
| `TypeError`, `KeyError` | **Permanent** | `PERMANENT_INVALID_ARGUMENTS` | **No** (`retry_count=0`) | Programming/signature/payload key error is deterministic. |
| `ValueError` (excluding `json.JSONDecodeError`) | **Permanent** | `PERMANENT_INVALID_VALUE` | **No** (`retry_count=0`) | Invalid UUID/value formatting is deterministic; `JSONDecodeError` is excluded as upstream HTTP truncation can be transient. |
| `requests.HTTPError` (`400`, `401`, `403`, `404`, `422`) | **Permanent** | `PERMANENT_HTTP_<status>` | **No** (`retry_count=0`) | Client/auth/not-found errors require config/credential intervention. |
| `requests.HTTPError` (`429`, `5xx`, other) | **Transient** | `TRANSIENT_HTTP_<status>` | **Yes** (bounded `max_retries`) | Rate limits and upstream 5xx are recoverable. |
| `ConnectionError`, `TimeoutError`, `OSError`, `requests.RequestException`, `redis.exceptions.RedisError`, `json.JSONDecodeError` | **Transient** | `TRANSIENT_INFRASTRUCTURE` | **Yes** (bounded `max_retries`) | Network/broker/service blips are recoverable. |
| Other `Exception` (e.g. `RuntimeError`) | **Transient** (default) | `TRANSIENT_RUNTIME` | **Yes** (bounded `max_retries`) | Conservative fallback preserves existing bounded retry behavior. |

---

## 3. Task Lifecycle & Security Behavior

1. **Permanent failure path:** `_execute_tracked_task()` immediately sets `status=FAILED`, `completed_at`, `duration_ms`, sanitized `error_message` (`[CLASSIFICATION] ExceptionClass: sanitized_detail`), preserves `retry_count=0`, and records `AuditLog(action="BACKGROUND_TASK_PERMANENT_FAILURE")`.
2. **Transient failure path:** Transitions through `RETRYING` (`retry_count` incremented, `countdown=2`) up to `max_retries`, transitioning to `COMPLETED` on recovery or `FAILED` (`Exhausted N retries`) if exhausted.
3. **Credential sanitization:** `_sanitize_error_detail()` strips `scheme://user:pass@` URL credentials (`\1://***@`) and truncates to 400 characters.
4. **Idempotency & Tenant Isolation:** Preserved (`uniq_active_task_idempotency_per_org` and `organization_id` filtering untouched).

---

## 4. Infrastructure Verification Update (`backend/scripts/verify_cloud_infrastructure.py`)

Updated Step 5 to assert:
- `failed_finished.status == BackgroundTaskRun.Status.FAILED`
- `failed_finished.retry_count == 0` (no unnecessary retries on `DataSource.DoesNotExist`)
- `PERMANENT_MISSING_RESOURCE`, `DoesNotExist`, and `DataSource matching query does not exist` in `error_message`
- `AuditLog(action="BACKGROUND_TASK_PERMANENT_FAILURE", resource_id=str(failed_finished.id))` exists
- `classify_task_exception()` matrix verified for `TimeoutError`, `ConnectionError`, and `InvalidTaskConfigurationError`

---

## 5. Validation & Infrastructure Results

### Local Validation (Executed This Session)
| Check | Result | Notes |
|---|---|---|
| `python -m py_compile scripts\verify_cloud_infrastructure.py` | Pass | Clean |
| `python manage.py check` | `0 issues (0 silenced)` | Clean |
| `python manage.py makemigrations --check --dry-run` | `No changes detected` | No migrations required |
| `python manage.py test` (Local SQLite) | `Ran 92 tests in 22.950s — OK (skipped=1)` | Includes 9 tests in `tests_retry_classification.py`; `CeleryRedisBrokerIntegrationTests` skipped locally (Redis offline) |
| `npm test -- --run` (`frontend`) | `1 passed (1)` | Clean |
| `npm run build` (`frontend`) | `✓ built in 711ms` | Clean |

### Cloud Infrastructure (PostgreSQL 16 / Redis 7 / Real Celery Workers / Beat)
- **Not yet re-run** for Day 13.2.5 (changes are uncommitted/unpushed; local host has no Docker/PostgreSQL/Redis running). Live verification of Step 5 (`retry_count == 0`) will execute on GitHub Actions upon publication.

---

## 6. Known Limitations & Production Readiness

- Live transient retry on a separate Celery worker process is verified via deterministic mocked unit tests (`test_transient_failure_retries_and_recovers_to_completed`) rather than fault-injection in `verify_cloud_infrastructure.py`.
- **Production Readiness:** Improved — eliminates wasted retries on deleted/invalid `DataSource` tasks while preserving bounded retries for transient infrastructure failures.
