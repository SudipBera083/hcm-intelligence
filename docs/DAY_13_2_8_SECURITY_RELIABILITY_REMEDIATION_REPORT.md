# Day 13.2.8 — Security & Distributed Task Reliability Remediation Report

**Date:** 2026-11-29  
**Baseline:** `main` (`c41bc6dca16ed883a7a17638a1433aa64b3abea8`)  
**Status:** **`READY FOR INDEPENDENT RE-AUDIT`** (uncommitted and unpushed)  

---

## 1. Executive Summary

Day 13.2.8 resolves all seven findings (`F-01A`, `F-01B`, `F-01D`, `F-02A`, `F-03`, `F-04`, `F-05`) plus the HTTP client-error classification improvement identified during the Day 13.2.7 independent security & reliability audit.

All remediation changes preserve existing uncommitted Day 13.2.5 and Day 13.2.6 work, existing untracked reports, and the `logs/` directory, with `ORACLE_HCM_ALLOW_LIVE=false` and zero live external calls.

---

## 2. Audit Findings, Root Causes & Code Changes

| Finding | Severity | Root Cause | Remediation Implemented | Files Changed |
|---|---|---|---|---|
| **F-01A** | High | `_KV_SECRET_RE` lacked optional closing quotes around JSON keys before `:`, so compact and pretty-printed JSON payloads (`"access_token": "..."`) bypassed redaction completely. | Added ordered `_KV_DOUBLE_QUOTED_RE` and `_KV_SINGLE_QUOTED_RE` passes supporting optional quotes around key names (`["']?<key>["']?\s*[=:]\s*`), escaped characters inside quotes, and all requested secret names/variants (`access_token`, `refresh_token`, `id_token`, `api_key`, `api-key`, `x-api-key`, `apikey`, `password`, `passwd`, `client_secret`, `client-secret`, `secret_key`, `secret-key`, `auth_token`, `auth-token`, `x-auth-token`, `secret`, `token`), plus optional JSON quotes in `_AUTH_HEADER_RE` and `_RAW_AUTH_HEADER_RE`. | `backend/apps/integrations/tasks.py` |
| **F-01B** | Medium | `_KV_SECRET_RE` terminated at whitespace even inside quotes (`password="secret containing spaces"` leaked `" 123"`), and hyphenated headers (`X-API-Key`, `X-Auth-Token`, `api-key`, `client-secret`) were excluded. | Handled double-quoted and single-quoted secret values *before* unquoted values; expanded `_EXPLICIT_SECRET_KEYS` with hyphenated and `X-*` header variants (`x[-_]api[-_]?key`, `x[-_]auth[-_]?token`, `api[-_]?key`, `client[-_]?secret`, `secret[-_]?key`, `auth[-_]?token`). | `backend/apps/integrations/tasks.py` |
| **F-01D** | Medium | Optional `Authorization` prefix in `_AUTH_HEADER_RE` and unguarded colon matching in `_KV_SECRET_RE` redacted ordinary English prose (`"The access token failed validation"`, `"Invalid token: unexpected EOF"`, `"User password: expired or must be reset"`). | Split `_AUTH_HEADER_RE` (explicit `Authorization` prefix) from `_STANDALONE_AUTH_SCHEME_RE` (requires token-like digits, symbols, or mixed-case >=12 chars), and separated `_KV_EXPLICIT_COLON_RE` (explicit credential identifiers) from `_KV_AMBIGUOUS_COLON_RE` (prose-common `password`/`secret`/`token` only redacted when the value has token-like structure). | `backend/apps/integrations/tasks.py` |
| **F-02A** | High | `_execute_tracked_task()` re-raised the raw `exc` via `raise self.retry(exc=exc, ...)` and bare `raise`, causing Celery's `CELERY_RESULT_BACKEND` (Redis) and worker logs/tracebacks to store and print unsanitized secrets. | Introduced `SanitizedTaskError` storing `original_exception_class`, `classification`, `is_transient`, and only the redacted message. Classification runs on the original `exc` inside `except Exception as exc:`, then control exits the `except` block cleanly before calling `self.retry(exc=pending_retry_exc, ...)` or raising `pending_final_exc`, ensuring `__cause__` and `__context__` never retain the raw secret-bearing exception. Updated `classify_task_exception()` to preserve classification metadata for `SanitizedTaskError`. | `backend/apps/integrations/tasks.py` |
| **F-03** | Medium | `_execute_tracked_task()` called `self.retry(exc=..., countdown=2)` without `max_retries=task_run.max_retries`, risking `MaxRetriesExceededError` leaving `BackgroundTaskRun` stuck in `RETRYING` if `CELERY_TASK_MAX_RETRIES > 3`. | Passed `max_retries=task_max_retries` explicitly to `self.retry(...)` and caught `(MaxRetriesExceededError, SanitizedTaskError)` so any retry-limit rejection cleanly transitions `BackgroundTaskRun` to `FAILED` with accurate `retry_count` and sanitized `error_message`. | `backend/apps/integrations/tasks.py` |
| **F-04** | Medium | `_execute_tracked_task()` loaded `task_run` once and unconditionally overwrote `status` (`RUNNING`, `COMPLETED`, `FAILED`), allowing late workers or redeliveries to overwrite terminal states set by `recover_stale_running_tasks()` or prior completions. | Added `TERMINAL_TASK_STATUSES = (COMPLETED, FAILED)` checks inside short `transaction.atomic()` + `select_for_update()` blocks (compatible with both PostgreSQL and SQLite) before `RUNNING`, `COMPLETED`, `RETRYING`, and `FAILED` writes, returning without executing or modifying already-terminal rows and preserving `recovered_at`, `recovery_reason`, and `result_json`. Moved `AuditLog` creation after the terminal transaction commits so logging errors cannot roll back task state. | `backend/apps/integrations/tasks.py` |
| **F-05** | Low | `get_connector()` silently fell back to `GenericRESTConnector()` for unknown `source_type` values, and `DataSourceViewSet.test_connection`, `DataSourceViewSet.sync`, and `IntegrationExecutionViewSet.retry` called `get_connector()` without validation. | Added `UnsupportedConnectorError(ValueError)` in `connectors.py`, removed the silent fallback in `get_connector()`, and added `_resolve_connector_or_bad_request()` in `views.py` returning HTTP `400 Bad Request` across all three API actions while preserving `MockHRISConnector`, `GenericRESTConnector`, and `OracleFusionHCMConnector`. | `backend/apps/integrations/connectors.py`, `backend/apps/integrations/views.py` |
| **HTTP 4xx** | Enhancement | `PERMANENT_HTTP_STATUSES` only covered `{400, 401, 403, 404, 422}`. | Expanded `PERMANENT_HTTP_STATUSES` to `{400, 401, 403, 404, 405, 410, 413, 414, 415, 422}` while keeping `408`, `409`, `429`, and `5xx` transient. | `backend/apps/integrations/tasks.py` |

Documentation updates:
- Updated `docs/SECURITY.md` and `docs/ARCHITECTURE.md` to reflect `SanitizedTaskError`, JSON/KV/header sanitization, terminal-state protection, `max_retries` propagation, and strict `get_connector()` validation.

---

## 3. Tests Added (`backend/apps/integrations/tests_retry_classification.py`)

Added 9 new regression tests (expanding the suite from 12 to 21 tests in `tests_retry_classification.py`, all using synthetic credentials):
1. `test_sanitize_json_quoted_spaces_headers_and_prose_preservation`: compact JSON, pretty-printed JSON, single-quoted JSON, double/single-quoted passwords with spaces, `X-API-Key`, `X-Auth-Token`, hyphenated KV names (`api-key`, `client-secret`, `secret-key`, `auth-token`), JSON `"authorization"` raw token, and negative prose preservation (`"The access token failed validation"`, `"Invalid token: unexpected EOF"`, `"User password: expired or must be reset"`, `"Basic authentication failed"`, `"Missing secret: environment variable not set"`, `"Authorization: failed due to upstream 503"`).
2. `test_http_client_error_classification_and_sanitized_wrapper_preservation`: HTTP `400/401/403/404/405/410/413/414/415/422` permanent vs `408/409/429/5xx` transient, plus `classify_task_exception()` on permanent and transient `SanitizedTaskError` wrappers.
3. `test_celery_result_backend_and_worker_propagation_never_expose_raw_secrets`: verifies `self.retry(exc=...)` receives `SanitizedTaskError`, `async_res.get()` raises `SanitizedTaskError` with `__cause__ is None` and `__context__ is None`, `current_app.backend.prepare_exception(final_exc)` and `traceback.format_exception(...)` contain zero raw secrets while preserving `ConnectionError` class context.
4. `test_max_retries_values_0_3_and_5_respected`: end-to-end eager dispatch testing `max_retries` = `0`, `3`, and `5`.
5. `test_max_retries_exceeded_error_transitions_to_failed_not_retrying`: mocks `self.retry` raising `MaxRetriesExceededError` and verifies `status == FAILED`, `retry_count == 0`, sanitized `error_message`.
6. `test_stale_recovery_cannot_be_overwritten_by_late_worker_completion_or_failure`: triggers `recover_stale_running_tasks()` mid-execution and verifies neither late completion nor late failure overwrites `FAILED`, `recovered_at`, `recovery_reason`, or `result_json`.
7. `test_existing_completed_task_is_protected_from_late_execution_or_failure`: verifies an existing `COMPLETED` task is not re-executed or overwritten on late redelivery.
8. `test_extraction_tasks_enforce_tenant_isolation_and_supported_connectors`: verifies `get_connector()` resolves `MockHRISConnector`, `GenericRESTConnector`, and `OracleFusionHCMConnector`, raises `UnsupportedConnectorError` for unknown types, and verifies cross-tenant isolation in `task_extract_employees` and `task_extract_assignments`.
9. `test_api_actions_reject_unsupported_connector_and_preserve_tenant_isolation`: verifies HTTP `400` on `datasource-test-connection`, `datasource-sync`, and `execution-retry` for unsupported `source_type`, plus `404` for cross-tenant access.

---

## 4. Verification Results

### Local Checks Executed After Final Code Edits

| Check | Command | Result |
|---|---|---|
| Django system check | `python manage.py check` | `System check identified no issues (0 silenced).` |
| Django migration check | `python manage.py makemigrations --check --dry-run` | `No changes detected` |
| Targeted retry/security suite | `python manage.py test apps.integrations.tests_retry_classification -v 2` | `Ran 21 tests in 1.214s — OK` |
| Full Django test suite (SQLite) | `python manage.py test` | `Ran 104 tests in 38.759s — OK (skipped=1)` (`CeleryRedisBrokerIntegrationTests` skipped locally because Redis is offline) |
| Frontend unit test | `npm test -- --run` | `1 passed (1)` |
| Frontend production build | `npm run build` | `✓ built in 1.12s` |

### Live Infrastructure Verification Status
- **Not executed locally:** Live PostgreSQL 16, live Redis 7, live Celery workers, and live Celery Beat were not running on the local machine (`1 skipped` in `manage.py test`; `scripts/verify_cloud_infrastructure.py` pending CI execution on GitHub Actions upon publication).
- **Live Oracle & Gemini:** `ORACLE_HCM_ALLOW_LIVE` remains `false`; no live Oracle or Gemini API calls were executed.

---

## 5. Remaining Limitations & Celery Persistence Assessment

1. **Celery Exception Leakage Check:** Within `_execute_tracked_task()`, raw `exc` is classified inside `except Exception as exc:`, redacted into `SanitizedTaskError`, and never passed to `self.retry()` or re-raised; exiting the `except` block before raising clears `sys.exc_info()` so `__cause__` and `__context__` remain `None`. Note that if a task raises an unhandled `BaseException` outside `_execute_tracked_task` (e.g., `BackgroundTaskRun.DoesNotExist` on an invalid `task_run_id` before `fn()` starts, or a task not wrapped by `_execute_tracked_task`), Celery handles it natively.
2. **Stale State Overwrite Protection:** `_execute_tracked_task()` acquires a row lock (`select_for_update()`) inside short `transaction.atomic()` blocks at entry and before every status write, aborting if `status in (COMPLETED, FAILED)`. Note that on SQLite (`TestCase`), `select_for_update()` is a no-op; true multi-process row-level locking semantics apply on PostgreSQL.
3. **Edge-case Sanitization Bounds:** `_sanitize_error_detail()` truncates to 400 characters *after* redaction. Arbitrary unstructured secrets without keys, headers, URLs, or recognized prefixes cannot be detected heuristically without risking excessive false positives.
4. **Live Multi-Process Transient Retry Recovery (Day 13.2.6 F-04):** Multi-process transient retry recovery remains verified via deterministic eager-mode unit tests rather than fault injection in `verify_cloud_infrastructure.py`.

---

## 6. Git Baseline & Working-Tree Status

- **Branch:** `main...origin/main`
- **Baseline commit:** `c41bc6dca16ed883a7a17638a1433aa64b3abea8` (`c41bc6d`)
- **Staged changes:** None (`0` files staged)
- **Modified tracked files:** `backend/apps/integrations/connectors.py`, `backend/apps/integrations/tasks.py`, `backend/apps/integrations/views.py`, `backend/scripts/verify_cloud_infrastructure.py`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md`
- **Untracked files preserved:** `backend/apps/integrations/tests_retry_classification.py`, `docs/DAY_13_2_4_PUBLICATION_REPORT.md`, `docs/DAY_13_2_5_TASK_RETRY_INTELLIGENCE_REPORT.md`, `docs/DAY_13_2_6_RELIABILITY_SECURITY_HARDENING_REPORT.md`, `docs/DAY_13_2_8_SECURITY_RELIABILITY_REMEDIATION_REPORT.md`, `logs/`
