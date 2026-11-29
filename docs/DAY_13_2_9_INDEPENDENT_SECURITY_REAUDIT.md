# Day 13.2.9 — Independent Security & Distributed Reliability Re-Audit

**Date:** 2026-11-29  
**Branch:** `main` (`main...origin/main`)  
**Baseline Commit:** `c41bc6dca16ed883a7a17638a1433aa64b3abea8`  
**Previous Audit:** Day 13.2.7 (`C — CHANGES REQUIRED BEFORE PUBLICATION`)  
**Verdict:** **`B. APPROVED WITH LOW-RISK OBSERVATIONS`**

---

## 1. Executive Summary

This strictly read-only re-audit evaluates the uncommitted Day 13.2.5, 13.2.6, and 13.2.8 changes against all seven findings from Day 13.2.7 (`F-01A`, `F-01B`, `F-01D`, `F-02A`, `F-03`, `F-04`, `F-05`) and the HTTP client-error classification update.

All seven prior findings and the HTTP 4xx classification update are **resolved** with no remaining critical or high-severity security/reliability blockers. Three low-risk observations remain:
1. **Cross-process `SanitizedTaskError` metadata fidelity:** Celery's JSON result backend (`prepare_exception` → `exception_to_python`) serializes only `exc.args` (`exc_message`), `exc_type`, and `exc_module`, dropping keyword-only attributes (`is_transient`, `classification`, `original_exception_class`) on deserialization. No secret leaks, and `_execute_tracked_task()` does not rely on deserialized `SanitizedTaskError` during retries, so impact is low.
2. **Hardcoded retry delay & eager-propagation edge case:** `_execute_tracked_task()` hardcodes `countdown=2` rather than `settings.CELERY_TASK_DEFAULT_RETRY_DELAY` (`5`), and `dispatch_background_task()`'s `except Exception:` handler would overwrite `task_run.status` if `CELERY_TASK_EAGER_PROPAGATES` were changed from `False` to `True`.
3. **Unverified live distributed infrastructure:** Live PostgreSQL 16 (`select_for_update()` row locking), Redis 7 broker/backend, Celery workers, and Celery Beat were not running locally; verification of those paths rests on code-level reasoning and SQLite/eager-mode automated tests (`1` Redis integration test skipped locally).

---

## 2. Git Baseline and Working-Tree Status

- **HEAD:** `c41bc6dca16ed883a7a17638a1433aa64b3abea8` (`main...origin/main`)
- **Staged changes:** None (`git diff --staged --stat` empty)
- **Whitespace/conflict check:** `git diff --check` exited `0` (LF/CRLF working-copy warnings only)
- **Modified tracked files (`6 files, +394 / -50`):**
  - `backend/apps/integrations/connectors.py`
  - `backend/apps/integrations/tasks.py`
  - `backend/apps/integrations/views.py`
  - `backend/scripts/verify_cloud_infrastructure.py`
  - `docs/ARCHITECTURE.md`
  - `docs/SECURITY.md`
- **Untracked files preserved:**
  - `backend/apps/integrations/tests_retry_classification.py`
  - `docs/DAY_13_2_4_PUBLICATION_REPORT.md`
  - `docs/DAY_13_2_5_TASK_RETRY_INTELLIGENCE_REPORT.md`
  - `docs/DAY_13_2_6_RELIABILITY_SECURITY_HARDENING_REPORT.md`
  - `docs/DAY_13_2_8_SECURITY_RELIABILITY_REMEDIATION_REPORT.md`
  - `docs/DAY_13_2_9_INDEPENDENT_SECURITY_REAUDIT.md` (this report)
  - `logs/`
- **Git state & safety flags:** No files were modified, staged, committed, or pushed; `ORACLE_HCM_ALLOW_LIVE` remains `false` by default.

---

## 3. Previous Findings & Resolution Status

| Finding | Previous Severity | Status | Evidence Summary |
|---|---|---|---|
| **F-01A** | High | **Resolved** | Directly verified `_sanitize_error_detail()` on compact JSON and pretty-printed JSON (`access_token`, `refresh_token`, `id_token`, `password`, `api_key`, `client_secret`); values redacted to `***` and JSON remains valid (`json.loads()` succeeds). |
| **F-01B** | Medium | **Resolved** | Directly verified double-quoted and single-quoted secrets with spaces (`password="***"`, `password='***'`) and hyphenated/`X-*` headers (`X-API-Key`, `X-Auth-Token`, `api-key`, `client-secret`, `secret-key`, `auth-token`). |
| **F-01D** | Medium | **Resolved** | Directly verified all 6 prose strings remain intact and readable without false-positive redaction. |
| **F-02A** | High | **Resolved (with Low-Risk Observation)** | `_execute_tracked_task()` classifies raw `exc`, redacts into `SanitizedTaskError`, and exits the `except` block before `self.retry()` / `raise`, leaving `__cause__` and `__context__` as `None`. `prepare_exception()` and `traceback.format_exception()` expose zero secrets. *Low-risk observation:* `exception_to_python()` drops keyword-only metadata (`is_transient`, `classification`) on JSON round-trip. |
| **F-03** | Medium | **Resolved** | `_execute_tracked_task()` passes `max_retries=task_max_retries` to `self.retry()` and catches `(MaxRetriesExceededError, SanitizedTaskError)` to transition `BackgroundTaskRun` to `FAILED` (never stuck in `RETRYING`). Verified for `max_retries` = `0`, `3`, `5`. |
| **F-04** | Medium | **Resolved (Code Reasoning + SQLite)** | Short `transaction.atomic()` + `select_for_update()` + `TERMINAL_TASK_STATUSES` checks guard every status transition (`RUNNING`, `COMPLETED`, `RETRYING`, `FAILED`) and preserve `recovered_at`, `recovery_reason`, and `result_json`. Live PostgreSQL row locking not executed locally. |
| **F-05** | Low | **Resolved** | `get_connector()` raises `UnsupportedConnectorError` with no silent fallback; `views.py` returns HTTP `400`; tasks fail permanently via `InvalidTaskConfigurationError`. |
| **HTTP 4xx** | Enhancement | **Resolved** | `PERMANENT_HTTP_STATUSES = {400, 401, 403, 404, 405, 410, 413, 414, 415, 422}`; `408`, `409`, `429`, `5xx`, timeouts, and connection errors classify as transient. |

---

## 4. Exact Files & Functions Reviewed

- `backend/apps/integrations/tasks.py`:
  - Regexes & constants (`TERMINAL_TASK_STATUSES`, `_EXPLICIT_SECRET_KEYS`, `_PROSE_AMBIGUOUS_SECRET_KEYS`, `_CREDENTIAL_URL_RE`, `_AUTH_HEADER_RE`, `_STANDALONE_AUTH_SCHEME_RE`, `_RAW_AUTH_HEADER_RE`, `_KV_DOUBLE_QUOTED_RE`, `_KV_SINGLE_QUOTED_RE`, `_KV_EQ_RE`, `_KV_EXPLICIT_COLON_RE`, `_KV_AMBIGUOUS_COLON_RE`, `_TOKEN_PREFIX_RE`, `PERMANENT_HTTP_STATUSES`)
  - `SanitizedTaskError`, `_sanitize_error_detail()`, `classify_task_exception()`
  - `dispatch_background_task()`, `_get_validated_data_source_and_connector()`, `_run_sync_for_source()`, `_execute_tracked_task()`, `recover_stale_running_tasks()`, `task_dispatch_due_schedules()`
  - `@shared_task` decorators on `task_sync_data_source`, `task_extract_employees`, `task_extract_assignments`, `task_run_scheduled_sync`
- `backend/apps/integrations/connectors.py`: `UnsupportedConnectorError`, `get_connector()`
- `backend/apps/integrations/views.py`: `_resolve_connector_or_bad_request()`, `DataSourceViewSet.test_connection`, `DataSourceViewSet.sync`, `IntegrationExecutionViewSet.retry`
- `backend/config/settings.py`: `CELERY_*` configuration lines `176–193`
- `backend/apps/integrations/tests_retry_classification.py`: all 21 test methods

---

## 5. Test Evidence

### Directly Executed Checks (Read-Only, This Session)

| Check | Command | Observed Result | Verification Type |
|---|---|---|---|
| Django system check | `.\.venv\Scripts\python.exe manage.py check` | `System check identified no issues (0 silenced).` | Directly verified |
| Migration check | `.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run` | `No changes detected` | Directly verified |
| Synthetic sanitization & Celery serialization probe | `.\.venv\Scripts\python.exe -` (inputs A–F, `prepare_exception`, `exception_to_python`) | All A–E redacted cleanly; A & B valid JSON; all 6 F prose strings preserved; `prepare_exception` secret-free; `exception_to_python` drops `is_transient`/`classification` | Directly verified |
| Focused retry & security suite | `.\.venv\Scripts\python.exe manage.py test apps.integrations.tests_retry_classification -v 2` | `Ran 21 tests in 1.336s — OK` | Automated test evidence |
| Full backend test suite (SQLite) | `.\.venv\Scripts\python.exe manage.py test` | `Ran 104 tests in 38.177s — OK (skipped=1)` | Automated test evidence |
| Frontend unit tests | `npm test -- --run` | `1 passed (1)` | Automated test evidence |
| Frontend production build | `npm run build` | `✓ built in 816ms` | Directly verified |

### Unverified Live Infrastructure
- **PostgreSQL 16**, **Redis 7**, **Celery Worker**, and **Celery Beat** were not running locally (`CeleryRedisBrokerIntegrationTests` skipped in `manage.py test`).
- **Live Oracle Fusion HCM & Gemini API** calls were not executed (`ORACLE_HCM_ALLOW_LIVE` remains `false`).

---

## 6. Exception Propagation & Persistence Analysis

- **Directly verified & code-level reasoning:**
  - Inside `_execute_tracked_task()`, `fn()` runs outside `transaction.atomic()`. On exception, `classify_task_exception(exc)` and `_sanitize_error_detail(exc)` run inside `except Exception as exc:`, and `SanitizedTaskError` is stored in `pending_retry_exc` or `pending_final_exc`.
  - Truncation (`sanitized[:400]`) occurs at the end of `_sanitize_error_detail()`, after all regex redactions.
  - `self.retry(exc=pending_retry_exc, ...)` and `raise pending_final_exc` occur *after* exiting the `except` block, so Python's active exception context is cleared (`__cause__ is None` and `__context__ is None`).
  - `current_app.backend.prepare_exception(err)` produces `{'exc_type': 'SanitizedTaskError', 'exc_message': ('[CLASSIFICATION] ExcClass: ...',), 'exc_module': 'apps.integrations.tasks'}` with zero raw secrets.
- **Observed low-risk gap:**
  - `current_app.backend.exception_to_python(prep)` reconstructs `SanitizedTaskError(*exc_message)`, which resets `is_transient=True`, `classification=""`, and `original_exception_class=""`. Calling `classify_task_exception()` on a deserialized permanent `SanitizedTaskError` returns `(True, 'TRANSIENT_RUNTIME')`. This does not affect worker retries inside `_execute_tracked_task()` (which re-executes `fn()`), nor does it leak secrets.

---

## 7. Task Concurrency Analysis

- **Code-level reasoning (PostgreSQL `READ COMMITTED` + `select_for_update()`):**
  - Every `BackgroundTaskRun.status` transition in `_execute_tracked_task()` (`RUNNING`, `COMPLETED`, `RETRYING`, `FAILED`) uses a short `transaction.atomic()` block locking only the single `BackgroundTaskRun` row (`select_for_update().get(id=task_run_id)`) and aborts if `status in TERMINAL_TASK_STATUSES`.
  - `fn()` runs outside any database transaction, avoiding long-held row locks or connection-pool starvation.
  - `recover_stale_running_tasks()` uses `select_for_update(skip_locked=True)` on PostgreSQL, skipping rows actively locked by a short status write, and sets `FAILED`, `recovered_at`, and `recovery_reason`.
  - `AuditLog.objects.create()` in `_execute_tracked_task()` runs *after* the terminal `transaction.atomic()` commits, preventing audit-log errors from rolling back task state and avoiding multi-table lock ordering issues.
- **Distinction:** SQLite (`TestCase`) treats `select_for_update()` as a no-op, so automated tests verify the state-machine guards sequentially/in-process, while true multi-process row locking on PostgreSQL is established by code-level reasoning and remains **unverified live**.

---

## 8. Multi-Tenant Security Assessment

- **API layer (`views.py`):** `DataSourceViewSet` and `IntegrationExecutionViewSet` inherit `OrganizationScopedMixin`, so `self.get_object()` scopes lookups to the caller's organization (`404` on cross-tenant access) before `_resolve_connector_or_bad_request()` runs (`400` on unsupported `source_type`). Verified by `test_api_actions_reject_unsupported_connector_and_preserve_tenant_isolation`.
- **Task layer (`tasks.py`):** `_get_validated_data_source_and_connector(organization_id, data_source_id)` filters `DataSource` by `id=data_source_id, organization_id=organization_id`, raising `ObjectDoesNotExist` (`PERMANENT_MISSING_RESOURCE`, 0 retries) on cross-tenant IDs. Verified by `test_extraction_tasks_enforce_tenant_isolation_and_supported_connectors` and `test_missing_identifier_and_cross_org_fail_immediately`.

---

## 9. Remaining Risks

1. **Unverified live PostgreSQL/Redis/Celery execution (Medium operational / Low code risk):** Multi-worker concurrency under PostgreSQL `select_for_update()` and real Redis JSON result-backend round-trips were not executed locally and depend on CI/staging (`verify_cloud_infrastructure.py`).
2. **`SanitizedTaskError` metadata loss across JSON deserialization (Low):** `exception_to_python()` drops keyword-only attributes if a caller inspects `AsyncResult.get()` exceptions with `classify_task_exception()`.
3. **Minor configuration drift (Low):** `_execute_tracked_task()` hardcodes `countdown=2` instead of `CELERY_TASK_DEFAULT_RETRY_DELAY` (`5`), and `dispatch_background_task()` assumes `CELERY_TASK_EAGER_PROPAGATES=False`.

---

## 10. Production-Readiness Assessment

- **Verdict:** **`B. APPROVED WITH LOW-RISK OBSERVATIONS`**
- The codebase is clean, well-tested locally (`104` backend tests passing with `1` Redis-offline skip, `21/21` focused security/retry tests passing, frontend test and build passing), and free of the high/medium secret-leakage, retry-hang, terminal-overwrite, and silent-connector-fallback defects identified in Day 13.2.7.
- **Recommended next step before/upon publication:** Run the GitHub Actions / cloud CI pipeline with live PostgreSQL 16, Redis 7, Celery Worker, and Celery Beat to close the live-infrastructure verification gap.
