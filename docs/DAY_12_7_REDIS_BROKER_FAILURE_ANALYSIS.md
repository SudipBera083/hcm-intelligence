# Day 12.7 — Redis Broker Integration Failure Analysis
## `CeleryRedisBrokerIntegrationTests.test_real_redis_broker_dispatch`

**Date:** 2026-11-27  
**Failing Test:** `apps.integrations.tests_celery.CeleryRedisBrokerIntegrationTests.test_real_redis_broker_dispatch`  
**Location:** `backend/apps/integrations/tests_celery.py:400`  
**Final Status:** **`READY FOR CI RERUN`**

---

## 1. Original Exception & Root Cause

### Original Exception
```text
File ".../kombu/transport/redis.py", line 119, in <module>
    from packaging.version import Version
ModuleNotFoundError: No module named 'packaging'
```

### Root Cause
1. `kombu 5.7.0` (pulled in by `celery>=5.4,<6.0`) imports `from packaging.version import Version` inside `kombu/transport/redis.py:119` when initializing the Redis broker transport.
2. `packaging` was **missing from `backend/requirements.txt`** and was not installed in the fresh CI virtual environment (nor in the local `.venv`).
3. Inside `dispatch_background_task()` (`backend/apps/integrations/tasks.py:181-195`):
   - `task_sync_data_source.delay(...)` attempted to acquire a Kombu Redis producer connection, triggering `import kombu.transport.redis`.
   - `ModuleNotFoundError: No module named 'packaging'` was raised.
   - `dispatch_background_task()` caught `Exception as exc`, marked `task_run.status = BackgroundTaskRun.Status.FAILED`, and set `error_message = "Broker dispatch failed (ModuleNotFoundError). ..."`.

---

## 2. Why the Failure Occurred Only in GitHub Actions

- **Locally:** No Redis server is running on `localhost:6379`, so `CeleryRedisBrokerIntegrationTests.test_real_redis_broker_dispatch` skipped at line 384 (`self.skipTest("Redis not available")`). Every other test ran either in eager mode (`CELERY_TASK_ALWAYS_EAGER=True`) or with `task_sync_data_source.delay` mocked, so `kombu.transport.redis` was never imported locally.
- **In GitHub Actions:** Redis 7 was live and healthy (`client.ping()` succeeded), so the test proceeded to `dispatch_background_task()` with `CELERY_TASK_ALWAYS_EAGER=False` and hit the missing `packaging` dependency in `kombu/transport/redis.py`.

---

## 3. Exact Fix Implemented

1. **`backend/requirements.txt`:** Added `packaging>=24.0,<27.0` alongside `celery>=5.4,<6.0` and `redis>=5.0,<8.0`. Installed `packaging-26.4` in local `.venv` and verified `import kombu.transport.redis` succeeds without error.
2. **`backend/apps/integrations/tests_celery.py` (`CeleryRedisBrokerIntegrationTests.test_real_redis_broker_dispatch`):**
   - Uses `settings.CELERY_BROKER_URL` directly (matching CI/environment configuration).
   - Verifies `task_sync_data_source.name` is registered in `task_sync_data_source.app.tasks`.
   - Includes `task_run.error_message` in the `assertEqual` failure message for immediate diagnostics if broker publication ever fails.
   - Verifies a queued message is present in Redis (`client.llen("celery") >= 1`).
   - Cleans up only the test's own message from the `"celery"` list (`client.lrem("celery", 1, raw_msg)`) in a `finally` block without flushing unrelated Redis keys.

---

## 4. Before / After Results

| Check | Before Fix | After Fix |
|---|---|---|
| `import kombu.transport.redis` | `ModuleNotFoundError: No module named 'packaging'` | `kombu.transport.redis imported OK` |
| `manage.py check` | `0 issues` | `0 issues` |
| `manage.py makemigrations --check --dry-run` | `No changes detected` | `No changes detected` |
| `manage.py test` (Local SQLite) | `Ran 70 tests — OK (skipped=1)` | `Ran 70 tests in 22.086s — OK (skipped=1)` (1 skipped locally because Redis is offline) |
| GitHub Actions (`PostgreSQL 16 + Redis 7`) | `FAILED (failures=1)` at `tests_celery.py:400` | Pending CI rerun after push |

---

## 5. Remaining Limitations

- Live execution of `CeleryRedisBrokerIntegrationTests` against PostgreSQL 16 and Redis 7 still requires pushing the updated `backend/requirements.txt` and `backend/apps/integrations/tests_celery.py` to GitHub Actions (local host has no running Redis/PostgreSQL).

---

**FINAL STATUS: `READY FOR CI RERUN`**
