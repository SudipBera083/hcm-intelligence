# Day 13.2.6 — Reliability & Security Hardening Report
## Remediation of Day 13.2.5 Independent Audit Findings (F-01, F-02, F-03, F-04)

**Date:** 2026-11-27  
**Baseline:** `main` (`c41bc6dca16ed883a7a17638a1433aa64b3abea8`, Day 13.2.5–13.2.6 uncommitted and unpushed)  
**Final Status:** **`READY FOR INDEPENDENT REVIEW`**

---

## 1. Findings Addressed

| Finding | Summary | Resolution |
|---|---|---|
| **F-01** | `_sanitize_error_detail()` only masked `scheme://user:pass@` URLs | Expanded to case-insensitively redact URL credentials (including `http`, `https`, `redis`, `rediss`, `postgres`, `postgresql`, and driver variants like `postgresql+psycopg2`), `Authorization` headers (`Bearer`, `Basic`, `Token`, and scheme-less raw tokens >= 8 chars), query/KV parameters (`access_token`, `refresh_token`, `id_token`, `api_key`, `apikey`, `password`, `passwd`, `client_secret`, `secret_key`, `secret`, `token`), and common token prefixes (`AIza...`, `sk-...`, `ghp_...`, `gho_...`, `xoxb-/xoxp-`, JWT `eyJ...`), while preserving diagnostic text and the 400-character cap. |
| **F-02** | All `OSError` and `RedisError` subclasses were classified as transient | Classified `(FileNotFoundError, NotADirectoryError, IsADirectoryError, PermissionError)` as `PERMANENT_FILESYSTEM_ERROR` and `(redis.exceptions.AuthenticationError, redis.exceptions.AuthorizationError)` as `PERMANENT_REDIS_AUTH_ERROR`, while retaining bounded retries (`TRANSIENT_INFRASTRUCTURE`) for `ConnectionResetError`, `redis.exceptions.ConnectionError`, `redis.exceptions.TimeoutError`, `redis.exceptions.BusyLoadingError`, and other transient `OSError`/`RedisError` subclasses. |
| **F-03** | `task_extract_employees()` and `task_extract_assignments()` could fall back to `GenericRESTConnector` for unsupported `source_type` values | Extracted `_get_validated_data_source_and_connector(organization_id, data_source_id)` and applied it uniformly across `_run_sync_for_source()`, `task_extract_employees()`, and `task_extract_assignments()`. |
| **F-04** | Live multi-process worker transient retry verification | Evaluated and documented as a future staging-harness enhancement rather than adding test-only fault-injection hooks to production Celery tasks. |

---

## 2. Implementation Details

### 2.1 Sanitization Behavior (`backend/apps/integrations/tasks.py`)
`_sanitize_error_detail(exc)` normalizes `str(exc) or exc.__class__.__name__` and applies five ordered, non-greedy regex passes before truncating to 400 characters:
1. `_CREDENTIAL_URL_RE`: `(?i)(https?|rediss?|postgres(?:ql)?(?:\+[a-z0-9_+-]+)?)://[^/@\s]+@` -> `\1://***@`
2. `_AUTH_HEADER_RE`: `(?i)((?:authorization\s*[:=]\s*)?(?:bearer|basic|token)\s+)[A-Za-z0-9._~+/=-]+` -> `\1***`
3. `_RAW_AUTH_HEADER_RE`: `(?i)(authorization\s*[:=]\s*['\"]?)[A-Za-z0-9._~+/=-]{8,}` -> `\1***` (redacts scheme-less raw header tokens while preserving short diagnostic words like `Authorization: failed`)
4. `_KV_SECRET_RE`: `(?i)\b((?:access_token|refresh_token|id_token|api_key|apikey|password|passwd|client_secret|secret_key|secret|token)\s*[=:]\s*['\"]?)([^&'\";\s,}\]]+)` -> `\1***`
5. `_TOKEN_PREFIX_RE`: redacts `AIza...`, `sk-...`, `ghp_...`, `gho_...`, `xoxb-/xoxp-`, and JWT `eyJ...` strings with `[REDACTED_TOKEN]`.

`_execute_tracked_task()` never stores raw unsanitized exception strings in `BackgroundTaskRun.error_message` or `AuditLog.details_json`: `RETRYING` states record only `{exc.__class__.__name__}`, `FAILED` states record `_sanitize_error_detail(exc)`, and `AuditLog` records only `classification`, `exception_class`, and `retry_count`.

### 2.2 Exception Classification Changes (`classify_task_exception()`)
- **Permanent (0 retries, immediate `FAILED` + `BACKGROUND_TASK_PERMANENT_FAILURE` `AuditLog`):**
  - `PermanentTaskError` / `InvalidTaskConfigurationError` -> `PERMANENT_TASK_CONFIGURATION`
  - `ObjectDoesNotExist` -> `PERMANENT_MISSING_RESOURCE`
  - `django.core.exceptions.ValidationError` -> `PERMANENT_INVALID_VALUE`
  - `FileNotFoundError`, `NotADirectoryError`, `IsADirectoryError`, `PermissionError` -> `PERMANENT_FILESYSTEM_ERROR`
  - `redis.exceptions.AuthenticationError`, `redis.exceptions.AuthorizationError` -> `PERMANENT_REDIS_AUTH_ERROR`
  - `TypeError`, `KeyError` -> `PERMANENT_INVALID_ARGUMENTS`
  - `ValueError` excluding `json.JSONDecodeError` -> `PERMANENT_INVALID_VALUE`
  - `requests.HTTPError` with status `400, 401, 403, 404, 422` -> `PERMANENT_HTTP_<status>`
- **Transient (bounded retry up to `max_retries=3`):**
  - `requests.HTTPError` with status `408, 409, 429, 5xx` -> `TRANSIENT_HTTP_<status>`
  - `ConnectionError`, `TimeoutError`, other `OSError` (e.g., `ConnectionResetError`), `requests.RequestException`, other `redis.exceptions.RedisError` (e.g., `ConnectionError`, `TimeoutError`, `BusyLoadingError`), `json.JSONDecodeError` -> `TRANSIENT_INFRASTRUCTURE`
  - Fallback `Exception` (e.g., `RuntimeError`) -> `TRANSIENT_RUNTIME`

**Ambiguous cases:** Generic `OSError` subclasses not in `_PERMANENT_FS_ERRORS` (e.g., `BrokenPipeError`, `ConnectionResetError`) and generic `redis.exceptions.RedisError` subclasses not in `_PERMANENT_REDIS_ERRORS` (e.g., `BusyLoadingError`, `ConnectionError`, `TimeoutError`) remain bounded-transient (`max_retries=3`) so temporary I/O or failover glitches can recover without risking infinite retries.

### 2.3 Connector Validation Changes
`_get_validated_data_source_and_connector(organization_id, data_source_id)` in `backend/apps/integrations/tasks.py`:
- Rejects empty `organization_id` or `data_source_id` with `InvalidTaskConfigurationError`.
- Enforces tenant ownership and existence via `DataSource.objects.select_related("organization").get(id=data_source_id, organization_id=organization_id)`.
- Validates `data_source.source_type in DataSource.SourceType.values` and raises `InvalidTaskConfigurationError` otherwise.
- Used uniformly by `_run_sync_for_source()`, `task_extract_employees()`, and `task_extract_assignments()`, preserving `MockHRISConnector`, `GenericRESTConnector`, and `OracleFusionHCMConnector` (`ORACLE_HCM_ALLOW_LIVE=false`).

---

## 3. Regression Tests & Verification Scope

All regression tests use synthetic credentials only (`tests_retry_classification.py`):
- Bearer, Basic, and scheme-less `Authorization` header redaction, plus diagnostic text preservation (`Authorization: failed ...`).
- Query-string and KV parameter redaction (`access_token`, `api_key`, `apikey`, `password`, `secret`).
- Case-insensitive `redis://`, `postgresql://`, and `HTTPS://` credential URL redaction.
- Token prefix redaction (`AIza...`, `sk-...`).
- `FileNotFoundError`, `NotADirectoryError`, `PermissionError`, and `ConnectionResetError` classification.
- `redis.exceptions.AuthenticationError`, `redis.exceptions.ConnectionError`, `redis.exceptions.TimeoutError`, and `redis.exceptions.BusyLoadingError` classification.
- Unsupported `source_type` failing immediately (`retry_count=0`, `PERMANENT_TASK_CONFIGURATION`) in both `task_extract_employees()` and `task_extract_assignments()`.

| Verification Layer | Scope & Status |
|---|---|
| **Unit & Eager-Mode Tests (`manage.py test`)** | **Executed locally (SQLite):** `Ran 95 tests in 23.585s — OK (skipped=1)`. |
| **Real Redis Broker Test (`CeleryRedisBrokerIntegrationTests`)** | **Skipped locally (1 skipped)** — Redis is not running on `localhost:6379` in this local environment; executes against live Redis 7 in CI. |
| **Actual Worker-Process Tests (`verify_cloud_infrastructure.py`)** | **Not executed locally** — requires running PostgreSQL, Redis, and Celery worker processes. |
| **Django Checks** | `manage.py check` (`System check identified no issues (0 silenced).`), `makemigrations --check --dry-run` (`No changes detected`). |
| **Frontend** | `npm test -- --run` (`1 passed`), `npm run build` (`✓ built in 454ms`). |

---

## 4. Security Assessment, Remaining Limitations & Production Readiness

- **Security Assessment:** Synthetic credential formats (`Bearer`, `Authorization`, `access_token`, `api_key`, `apikey`, `password`, `secret`, `redis://`, `postgresql://`, `https://`, `AIza...`, `sk-...`) are redacted prior to persistence in `BackgroundTaskRun.error_message`, and `AuditLog` stores only classification metadata and exception class names. `ORACLE_HCM_ALLOW_LIVE` remains `false`, no live Gemini calls are triggered, and no database migrations are required.
- **Remaining Limitations (F-04):** Deterministic live multi-process worker fault injection for transient retries is not included in production task code to avoid test-only hooks; end-to-end live worker verification should be executed in CI/staging with a real Redis broker and Celery worker.
- **Production Readiness:** **`READY FOR INDEPENDENT REVIEW`** — all Day 13.2.5 and Day 13.2.6 changes remain uncommitted and unpushed for review.
