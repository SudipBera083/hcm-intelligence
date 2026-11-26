# Day 9 Infrastructure Report
## HCM Intelligence — Infrastructure Inspection & Verification

**Date:** 2026-11-27  
**Release Baseline:** v0.5.0 (Day 6–8 uncommitted changes preserved)  
**Primary Stack:** Django 6.1.3 + DRF 3.18.3 + Celery 5.7.0 + Redis client 8.2.0 + React/TypeScript/Vite  

---

## Executive Classification Matrix

| Component | Classification | Evidence & Scope |
|---|---|---|
| **Django Settings & DB Selector** | **Verified live** | `manage.py check` (0 issues), `makemigrations --check --dry-run` (no changes) |
| **SQLite Development DB** | **Verified live** | Full 59-test suite (`58 passed, 1 skipped`) + Day 8 benchmarks (1K–100K) |
| **PostgreSQL** | **Not tested** | TCP `127.0.0.1:5432` refused; `psql`/`pg_isready` absent; `psycopg[binary]` not installed; Docker daemon offline. Verification script `backend/scripts/verify_postgres.py` prepared. |
| **Redis Broker** | **Not tested** | TCP `127.0.0.1:6379` refused; `redis-cli`/`redis-server` absent; Docker daemon offline. `CeleryRedisBrokerIntegrationTests` skipped (`Redis not available`). |
| **Celery Worker (Real Broker)** | **Not tested** | Cannot start real worker without live Redis broker. |
| **Celery Tasks (Eager / Mocked)** | **Mocked only** | 13 unit tests in `apps/integrations/tests_celery.py` pass under `CELERY_TASK_ALWAYS_EAGER=True` with mocked Gemini/PDF services. |
| **Celery Beat (Real Scheduler)** | **Not tested** | No `CELERY_BEAT_SCHEDULE` configured in `config/celery.py` or `config/settings.py`; requires live Redis broker. |
| **SyncSchedule & Scheduled Sync Logic** | **Partially verified** | 5 tests in `apps/integrations/tests_beat.py` pass in eager mode (`HOURLY`/`DAILY`/`WEEKLY`, `compute_next_run()`, enable/disable skip, overlap prevention). |
| **Retry & Idempotency Logic** | **Partially verified** | Verified in eager/mocked unit tests (`PENDING -> RUNNING -> COMPLETED/FAILED/RETRYING`, duplicate `idempotency_key` prevention). Multi-worker concurrency **Not tested**. |
| **Multi-Worker Concurrency** | **Not tested** | Requires live Redis + multiple worker processes. |
| **Monitoring Endpoint (`/monitoring/summary/`)** | **Partially verified** | `check_redis_health()` verified not to falsely report healthy in eager mode (`available: False, eager_mode: True`); live Redis/worker reporting **Not tested**. |
| **Oracle Fusion HCM & Gemini Live Calls** | **Mocked only** | `ORACLE_HCM_ALLOW_LIVE=False` enforced; no production Gemini calls made. |

---

## 1. Environment Details

| Item | Observed Value |
|---|---|
| **OS** | Microsoft Windows NT 10.0.26200.0 (Windows 11) |
| **Python** | 3.15.2 (`backend\.venv\Scripts\python.exe`) |
| **Django** | 6.1.3 |
| **Django REST Framework** | 3.18.3 |
| **drf-spectacular** | 0.30.0 |
| **Celery** | 5.7.0 |
| **redis (Python client)** | 8.2.0 |
| **ReportLab** | 5.1.2 |
| **psycopg[binary]** | **Not installed** (commented out in `backend/requirements.txt`) |
| **Docker CLI** | 29.9.3 (`C:\Users\sudip\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe`) |
| **Docker Daemon** | **Not running** (`dockerDesktopLinuxEngine` pipe missing; WSL distro `docker-desktop` state: `Stopped`) |
| **PostgreSQL CLI / Server** | **Not installed / Not running** (`psql`/`pg_isready` not found; `127.0.0.1:5432` connection refused) |
| **Redis CLI / Server** | **Not installed / Not running** (`redis-cli`/`redis-server` not found; `127.0.0.1:6379` connection refused) |
| **Last Git Commit** | `59adc09` (`feat: release HCM Intelligence v0.5.0`) |

---

## 2. PostgreSQL Setup and Verification

**Classification: Not tested**

### 2.1 Configuration Inspection (`backend/config/settings.py`)
`config/settings.py` already supports environment-driven database selection without hardcoded credentials:
- `DB_ENGINE=postgresql` selects `django.db.backends.postgresql` using `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, and `POSTGRES_PORT`.
- Default (`sqlite`) falls back to `BASE_DIR / "db.sqlite3"` for lightweight local development.
- All existing migrations across `accounts`, `employees`, `integrations`, and `quality` are preserved (`makemigrations --check --dry-run` reports `No changes detected`).

### 2.2 Verification Attempts & Missing Prerequisites
1. Checked `pg_isready` / `psql` in `PATH` → not found.
2. Tested TCP `127.0.0.1:5432` → actively refused.
3. Checked `pip show psycopg` → not installed in `backend\.venv`.
4. Attempted to start Docker Desktop (`Docker Desktop.exe`) → WSL `docker-desktop` distro remained `Stopped` and named pipe `//./pipe/dockerDesktopLinuxEngine` did not come online.

### 2.3 Prepared Verification Script
Created `backend/scripts/verify_postgres.py` to verify (once PostgreSQL is running):
1. `connection.vendor == "postgresql"`
2. Model CRUD (`Organization`, `User`, `DataSource`, `Employee`)
3. `transaction.atomic()` rollback
4. Organization-level isolation (`org_a` vs `org_b`)
5. Index usage via `.explain(analyze=True)` on `Employee(organization, employee_number)`
6. Cleanup in `finally` block

### 2.4 Setup Instructions for Live PostgreSQL Verification
```powershell
# 1. Ensure Docker Desktop is running (or install PostgreSQL 16 locally)
docker run -d --name hcm-postgres `
  -e POSTGRES_DB=hcm_intelligence `
  -e POSTGRES_USER=hcm_user `
  -e POSTGRES_PASSWORD=hcm_dev_local `
  -p 5432:5432 postgres:16-alpine

# 2. Install psycopg driver
cd backend
.\.venv\Scripts\pip.exe install "psycopg[binary]>=3.2,<4.0"

# 3. Set environment variables (never commit credentials)
$env:DB_ENGINE="postgresql"
$env:POSTGRES_DB="hcm_intelligence"
$env:POSTGRES_USER="hcm_user"
$env:POSTGRES_PASSWORD="hcm_dev_local"
$env:POSTGRES_HOST="localhost"
$env:POSTGRES_PORT="5432"

# 4. Migrate and verify
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe scripts\verify_postgres.py
.\.venv\Scripts\python.exe manage.py test
```

---

## 3. Redis Setup and Verification

**Classification: Not tested**

### 3.1 Configuration Inspection
In `backend/config/settings.py`:
- `CELERY_BROKER_URL` defaults to `redis://localhost:6379/0`
- `CELERY_RESULT_BACKEND` defaults to `redis://localhost:6379/0`
- `CELERY_TASK_ALWAYS_EAGER` defaults to `True`
- `CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = False`

### 3.2 Availability Check
- `redis-cli` / `redis-server` not in `PATH`.
- TCP `127.0.0.1:6379` actively refused.
- `CeleryRedisBrokerIntegrationTests.test_real_redis_broker_dispatch` in `apps/integrations/tests_celery.py` connected to `localhost:6379` with `socket_connect_timeout=0.5` and skipped cleanly (`Redis not available`).

### 3.3 Setup Instructions for Live Redis Verification
```powershell
docker run -d --name hcm-redis -p 6379:6379 redis:7-alpine
docker exec hcm-redis redis-cli ping
# Expected: PONG
```

---

## 4. Celery Worker Verification

**Classification: Not tested (live worker) / Mocked only (eager-mode unit tests)**

- Real Celery worker execution (`celery -A config worker --loglevel=info --pool=solo`) could not be run because Redis is offline.
- **Eager-mode verification** was executed via `backend/apps/integrations/tests_celery.py` (`CELERY_TASK_ALWAYS_EAGER=True`) with mocked Gemini (`GeminiInvestigationService.analyze_issue`) and PDF (`build_pdf_report`) calls.

---

## 5. Celery Beat Verification

**Classification: Not tested (live Beat process) / Partially verified (schedule model & task logic)**

### 5.1 Architectural Finding
- `SyncSchedule` (`apps/integrations/models.py`) and `task_run_scheduled_sync` (`apps/integrations/tasks.py`) are implemented.
- **Gap identified:** Neither `backend/config/celery.py` nor `backend/config/settings.py` defines `CELERY_BEAT_SCHEDULE` or a periodic Beat poller task to scan due `SyncSchedule` rows (`is_enabled=True, next_run_at <= now`) and dispatch `task_run_scheduled_sync`.
- Running `celery -A config beat` currently has no registered periodic beat entries unless `django-celery-beat` or a `CELERY_BEAT_SCHEDULE` poller task is added.

### 5.2 Schedule Logic Tests (`apps/integrations/tests_beat.py`)
5 tests executed and passed in eager mode:
1. `SyncSchedule` creation for `HOURLY`, `DAILY`, `WEEKLY`.
2. `compute_next_run()` accuracy for `HOURLY` (+1h), `DAILY` (+1d), `WEEKLY` (+1w), `MANUAL` (`None`).
3. Disabled schedule (`is_enabled=False`) returns `{"skipped": True, "reason": "Schedule is disabled"}`.
4. Enabled schedule (`is_enabled=True`) executes sync and updates `last_run_at` and `next_run_at`.
5. Overlapping schedule prevention returns existing `BackgroundTaskRun` (`created=False`) when `RUNNING`.

---

## 6. Background Task Results

**Classification: Mocked only (Eager mode on SQLite)**

All 7 Celery tasks were verified in `apps/integrations/tests_celery.py`:
- `task_sync_data_source` (`integrations.tasks`)
- `task_extract_employees` (`integrations.tasks`)
- `task_extract_assignments` (`integrations.tasks`)
- `task_run_validation_scan` (`quality.tasks`)
- `task_run_reconciliation` (`quality.tasks`)
- `task_run_ai_investigation` (`quality.tasks`, mocked `GeminiInvestigationService.analyze_issue`)
- `task_generate_pdf_report` (`quality.tasks`, mocked `build_pdf_report`)

---

## 7. Retry and Idempotency Results

**Classification: Partially verified (single-process eager/mocked tests)**

Verified in `apps/integrations/tests_celery.py`:
- **State machine (`COMPLETED`):** `PENDING -> RUNNING -> COMPLETED`, sets `started_at`, `completed_at`, `duration_ms >= 1`.
- **State machine (`FAILED`):** `PENDING -> RUNNING -> FAILED`, captures `error_message`.
- **Retry behavior:** Mocked transient failure triggers `RETRYING` state and increments `retry_count` before terminal `FAILED`.
- **Idempotency (`PENDING` / `RUNNING`):** `dispatch_background_task()` with identical `(organization, idempotency_key)` returns `(existing, False)` without creating a duplicate `BackgroundTaskRun`.
- **Organization isolation:** Cross-organization `data_source_id` fails safely (`DoesNotExist`) without leaking Org B data into Org A.

---

## 8. Multi-Worker Results

**Classification: Not tested**

- Multi-worker concurrent dispatch against Redis and PostgreSQL was not executed due to missing Redis/PostgreSQL infrastructure.
- **Code inspection note:** `dispatch_background_task()` uses `BackgroundTaskRun.objects.filter(...).first()` followed by `.create()` without `select_for_update()` or a partial unique DB constraint on `(organization, idempotency_key)` for active statuses. Under high concurrency across multiple API/worker processes on PostgreSQL, two simultaneous dispatches could race past the `.filter().first()` check.

---

## 9. Monitoring Verification

**Classification: Partially verified**

Inspected `MonitoringSummaryView` (`apps/integrations/views.py`) and `check_redis_health()` (`apps/integrations/tasks.py`):
- `check_redis_health()` returns `{"available": False, "eager_mode": True, "error": ""}` when `CELERY_TASK_ALWAYS_EAGER=True`, ensuring eager mode does **not** falsely report Redis as healthy.
- When `CELERY_TASK_ALWAYS_EAGER=False`, `check_redis_health()` performs a 0.3s `redis.ping()` without exposing `CELERY_BROKER_URL` credentials.
- `MonitoringSummaryView` aggregates `running_tasks` (includes `RUNNING` and `RETRYING`), `pending_jobs`, `completed_tasks`, `failed_tasks`, `total_retries`, `avg_duration_ms`, `last_successful_sync`, `critical_alerts`, and `redis_status`.
- **Gaps identified:**
  - `retrying_tasks` is combined into `running_tasks` rather than exposed as a separate counter.
  - Active Celery worker availability (`app.control.inspect().ping()`) is not reported.

---

## 10. Test Suite Results (Strictly Separated by Database)

### 10.1 SQLite Test Results (Executed This Session)
| Command | Result |
|---|---|
| `python manage.py check` | `System check identified no issues (0 silenced).` |
| `python manage.py makemigrations --check --dry-run` | `No changes detected` |
| `python manage.py test apps.integrations.tests_celery apps.integrations.tests_beat` | `Ran 19 tests in 18.325s — OK (skipped=1)` (`CeleryRedisBrokerIntegrationTests` skipped) |
| `python manage.py test` (full suite) | `Ran 59 tests in 35.184s — OK (skipped=1)` |
| `npm test -- --run` (`frontend`) | `1 passed (1)` (`src/App.test.tsx`) |
| `npm run build` (`frontend`) | `✓ built in 561ms` (`tsc && vite build`, 2826 modules) |

### 10.2 PostgreSQL Test Results
- **Not tested** — no PostgreSQL server available on this machine.

### 10.3 SQLite Day 8 Benchmark Reference (Not PostgreSQL)
- From `docs/DAY_8_SCALABILITY_REPORT.md` (measured on SQLite only): 1K–100K synthetic employees; quality scoring O(1) memory (46.75 ms, 0.04 MB at 100K); reconciliation 24.9s at 100K. **PostgreSQL benchmarks have not been run.**

---

## 11. Failures, Limitations & Production Deployment Recommendations

### 11.1 Failures & Limitations
1. **No live PostgreSQL, Redis, or Docker daemon:** Real distributed execution, PostgreSQL migrations/indexes, and multi-worker concurrency could not be verified live.
2. **Subagent command approval timeout:** Swarm worker `run_command` calls timed out waiting for interactive permission approval; all test executions were run directly by the coordinator.
3. **Celery Beat scheduler gap:** `SyncSchedule` has no `CELERY_BEAT_SCHEDULE` periodic dispatcher yet.
4. **Concurrency race window in `dispatch_background_task()`:** Needs `transaction.atomic()` + `select_for_update()` or a PostgreSQL partial unique index on `(organization_id, idempotency_key)` where `status IN ('PENDING', 'RUNNING', 'RETRYING')`.

### 11.2 Production Deployment Recommendations
1. Provision managed **PostgreSQL 16+** and **Redis 7+** with TLS and authentication (`POSTGRES_PASSWORD`, `CELERY_BROKER_URL` via secrets manager, never `.env` committed).
2. Add `psycopg[binary]>=3.2,<4.0` to `backend/requirements.txt` and run `manage.py migrate` + `scripts/verify_postgres.py`.
3. Add a periodic Beat dispatcher task + `CELERY_BEAT_SCHEDULE` (or `django-celery-beat`) to enqueue due `SyncSchedule` jobs.
4. Harden `dispatch_background_task()` with a PostgreSQL partial unique index for active `idempotency_key`s.
5. Add separate `retrying_tasks` and Celery worker ping/heartbeat checks to `MonitoringSummaryView` (cached with short TTL so monitoring stays fast).
6. Keep `ORACLE_HCM_ALLOW_LIVE=false` until authorized Oracle MyLearn/Fusion credentials are confirmed safe for live testing.
