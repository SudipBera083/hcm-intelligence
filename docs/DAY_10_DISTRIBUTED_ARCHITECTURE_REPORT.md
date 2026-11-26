# Day 10 Distributed Task Architecture & Infrastructure Reliability Report

**Date:** 2026-11-27  
**Release Baseline:** v0.5.0 (Day 6–9 uncommitted changes preserved)  
**Primary Stack:** Django 6.1.3 + DRF 3.18.3 + Celery 5.7.0 + Redis client 8.2.0 + React/TypeScript/Vite  

---

## 1. Task Dispatch Architecture

`dispatch_background_task()` in `backend/apps/integrations/tasks.py` separates **database state creation** from **broker enqueueing**:

1. **Transaction-safe reservation:** Inside `transaction.atomic()`, the dispatcher acquires row-level locks (`select_for_update()`) on any active `BackgroundTaskRun` matching `(organization, idempotency_key)` with status in `('PENDING', 'RUNNING', 'RETRYING')`.
2. **Post-commit broker dispatch:** Only *after* the `transaction.atomic()` block commits does `dispatch_background_task()` call `task_fn.apply(...)` (when `CELERY_TASK_ALWAYS_EAGER=True`) or `task_fn.delay(...)` (when `CELERY_TASK_ALWAYS_EAGER=False`). This eliminates the race where a remote Celery worker picks up a message before the `PENDING` row is visible in the database.
3. **Broker failure safety:** If `.delay()` raises, the `BackgroundTaskRun` is marked `FAILED` with a sanitized message that never exposes `CELERY_BROKER_URL` credentials.

---

## 2. Idempotency Strategy

- **Active-only uniqueness:** A logical operation key (`idempotency_key`) blocks duplicate concurrent execution while a run is `PENDING`, `RUNNING`, or `RETRYING`.
- **Reusable after completion or failure:** Once a `BackgroundTaskRun` transitions to `COMPLETED` or `FAILED`, subsequent dispatches with the same `(organization, idempotency_key)` create a new `BackgroundTaskRun` and execute normally.
- **Organization isolation:** Uniqueness is scoped by `(organization_id, idempotency_key)`, allowing different organizations to use identical logical keys independently.
- **Race recovery:** A nested savepoint (`with transaction.atomic():`) wraps `BackgroundTaskRun.objects.create(...)`. If two concurrent transactions race past the initial lookup on PostgreSQL and hit the database unique constraint (`IntegrityError`), the savepoint rolls back and the existing active `BackgroundTaskRun` is returned with `created=False`.

---

## 3. Database Constraints & Migrations

Added migration `backend/apps/integrations/migrations/0004_backgroundtaskrun_recovered_at_and_more.py`:
- `BackgroundTaskRun.recovered_at` (`DateTimeField(null=True, blank=True)`)
- `BackgroundTaskRun.recovery_reason` (`TextField(blank=True, default="")`)
- Partial `UniqueConstraint`:
  ```python
  models.UniqueConstraint(
      fields=["organization", "idempotency_key"],
      condition=Q(status__in=["PENDING", "RUNNING", "RETRYING"]) & ~Q(idempotency_key=""),
      name="uniq_active_task_idempotency_per_org",
  )
  ```

### Database-Specific Behavior
- **PostgreSQL:** Creates a true partial unique index (`CREATE UNIQUE INDEX ... WHERE status IN (...) AND NOT (idempotency_key = '')`) and enforces `select_for_update()` row locking under concurrency.
- **SQLite:** Python 3.15 ships SQLite with partial unique index support, so `uniq_active_task_idempotency_per_org` is enforced at the DB level in local dev/tests. However, SQLite ignores `select_for_update()` and serializes writes at the database file level, so **PostgreSQL concurrency correctness is NOT claimed without live PostgreSQL testing**.

---

## 4. Celery Beat Dispatcher Design

Added `task_dispatch_due_schedules` (`backend/apps/integrations/tasks.py`) and `CELERY_BEAT_SCHEDULE` (`backend/config/settings.py`):
- **Schedule polling:** Runs every `CELERY_BEAT_POLL_SECONDS` (default `60` seconds) via Celery Beat without adding external dependencies (`django-celery-beat` not required).
- **Due & enabled selection:** Selects `SyncSchedule` rows where `is_enabled=True`, `frequency != 'MANUAL'`, and `next_run_at IS NULL OR next_run_at <= now`.
- **Transaction-safe claiming:** Uses `transaction.atomic()` + `select_for_update(skip_locked=True)` (on backends supporting `SKIP LOCKED`, falling back to `select_for_update()` on SQLite) to update `last_run_at` and advance `next_run_at = compute_next_run(frequency, now)` before enqueueing.
- **Asynchronous & overlap-safe:** Enqueues `task_run_scheduled_sync` via `dispatch_background_task(..., idempotency_key=f"schedule:{sched_id}")` rather than running sync inline. If a previous run for that schedule is still `PENDING`/`RUNNING`/`RETRYING`, `created=False` prevents overlapping execution.
- **Failure isolation:** Each schedule is wrapped in its own `try/except` block so one failing schedule does not halt the rest of the poller.

---

## 5. Monitoring Metrics (`MonitoringSummaryView`)

Updated `GET /api/v1/monitoring/summary/` (`backend/apps/integrations/views.py`):
- `pending_tasks` (and `pending_jobs` alias preserved for frontend compatibility)
- `running_tasks` (`Status.RUNNING` only)
- `retrying_tasks` (`Status.RETRYING` separated from `running_tasks`)
- `completed_tasks`
- `failed_tasks`
- `total_retries`
- `active_workers` (`int`)
- `worker_status` (`available`, `active_workers`, `eager_mode`, `verified`, `note`)
- `redis_available` (`bool`) & `redis_status` (`available`, `eager_mode`, `error`)
- `last_successful_sync`

---

## 6. Worker Health Detection

Implemented `check_celery_workers_health(timeout=0.5)` in `backend/apps/integrations/tasks.py`:
- **Brief caching:** Caches results in `django.core.cache` (`hcm:monitoring:celery_workers`, TTL `10s`) to keep `/monitoring/summary/` fast.
- **Eager mode honesty:** When `CELERY_TASK_ALWAYS_EAGER=True`, immediately returns `available: False, active_workers: 0, eager_mode: True, verified: False` with note `"Eager mode enabled; distributed workers are not verified."`
- **Redis offline degradation:** When `CELERY_TASK_ALWAYS_EAGER=False` and Redis is unreachable, returns a safe degraded status (`verified: False`, `active_workers: 0`) without exposing `CELERY_BROKER_URL` or credentials.
- **Live inspection:** When Redis is reachable, calls `current_app.control.inspect(timeout=0.5).ping()` to count active workers.

---

## 7. Stale Task Recovery

Implemented `recover_stale_running_tasks(organization=None, stale_after_seconds=None, actor=None)` in `backend/apps/integrations/tasks.py`:
- **Configurable threshold:** `TASK_STALE_RUNNING_SECONDS` in `settings.py` (default `1800` seconds).
- **No blind auto-retry:** Marks stale `RUNNING` tasks as `FAILED` (never auto-retries potentially in-flight work), records `recovered_at` and `recovery_reason`, and writes an `AuditLog` (`action="STALE_TASK_RECOVERED"`).
- **Concurrency & tenant safety:** Filters by `organization` when provided and uses `transaction.atomic()` + `select_for_update(skip_locked=...)` so two recovery processes cannot recover the same task twice.

---

## 8. Test Results & Remaining Infrastructure Limitations

### Executed Test Results (SQLite / Eager + Mocked External Calls)
| Command | Result | Notes |
|---|---|---|
| `python manage.py check` | Passed (`0 issues`) | Local SQLite |
| `python manage.py makemigrations --check --dry-run` | Passed (`No changes detected`) | Migration `0004` verified |
| `python manage.py test` | **70 tests: 69 passed, 1 skipped** (`36.550s`) | Includes 11 new Day 10 tests in `tests_distributed.py`; `CeleryRedisBrokerIntegrationTests` skipped (Redis offline) |
| `npm test -- --run` | **1 passed (1)** | Frontend Vitest |
| `npm run build` | **Passed (`501ms`)** | TypeScript + Vite production bundle |

### Remaining Infrastructure Limitations
- **Live PostgreSQL:** Not verified (no PostgreSQL server or Docker daemon available on development machine). Concurrent `select_for_update()` / `SKIP LOCKED` / partial unique index behavior under real multi-process contention remains unverified against PostgreSQL.
- **Live Redis + Celery Worker + Celery Beat:** Not verified (no Redis server available). Live broker inspection (`control.inspect().ping()`), real Beat tick dispatch, and multi-worker crash recovery remain unverified against live infrastructure.
- **Oracle Fusion HCM & Gemini:** `ORACLE_HCM_ALLOW_LIVE=False` enforced; all external calls mocked.
