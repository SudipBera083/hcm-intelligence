# Day 11 Staging Infrastructure & Provisioning Report
## HCM Intelligence — Infrastructure Provisioning & Staging Preparation

**Date:** 2026-11-27  
**Release Baseline:** v0.5.0 (Day 6–10 uncommitted changes preserved)  
**Primary Stack:** Django 6.1.3 + DRF 3.18.3 + Celery 5.7.0 + Redis client 8.2.0 + React/TypeScript/Vite  

---

## Executive Classification Matrix

| Component | Classification | Evidence & Scope |
|---|---|---|
| **Environment Diagnosis** | **Verified live** | Checked Docker CLI/daemon, WSL2, disk, RAM, Python, PostgreSQL, Redis. |
| **Docker Compose & Dockerfile** | **Partially verified** | Created `docker-compose.yml` + `backend/Dockerfile`; validated via `docker compose config --quiet` (`VALID`). Container runtime **Not tested** (Docker daemon offline). |
| **PostgreSQL 16 (Live Runtime)** | **Not tested** | TCP `127.0.0.1:5432` refused; `psycopg[binary]` not installed in local venv; Docker daemon offline. `backend/scripts/verify_postgres.py` prepared. |
| **Redis 7 (Live Runtime)** | **Not tested** | TCP `127.0.0.1:6379` refused; Docker daemon offline. `CeleryRedisBrokerIntegrationTests` skipped (`Redis not available`). |
| **Celery Worker (Live Process)** | **Not tested** | Cannot start real worker without live Redis broker. |
| **Celery Beat (Live Process)** | **Not tested** | Cannot start real Beat scheduler without live Redis broker. |
| **Distributed Reliability & Multi-Worker Concurrency** | **Not tested** | Requires live PostgreSQL + Redis + multiple worker processes. |
| **Task Idempotency, Beat Poller & Stale Recovery (Eager/Mocked)** | **Mocked only** | Verified in unit/API tests (`70 tests: 69 passed, 1 skipped` on SQLite + eager mode). |
| **Monitoring API (`/monitoring/summary/`)** | **Partially verified** | Verified eager-mode and Redis-offline degraded reporting in `tests_distributed.py`; live worker ping **Not tested**. |
| **Security Controls (`ORACLE_HCM_ALLOW_LIVE=false`, no committed secrets)** | **Verified live** | `.env` gitignored; `docker-compose.yml` uses env substitution with no hardcoded passwords and internal-only PostgreSQL/Redis networking. |

---

## 1. Phase 1 — Environment Diagnosis

| Check | Observed Result |
|---|---|
| **Docker Desktop CLI** | `Docker version 29.9.3, build 5457199` (`C:\Users\sudip\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe`) |
| **Docker Daemon** | **NOT RUNNING** — `failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.` |
| **WSL2 Status** | Default distribution `docker-desktop` (Version 2), State: **`Stopped`** |
| **Available Disk (`C:`)** | `199.19 GB` free (`276.57 GB` used) |
| **Available RAM** | **`0.83 GB` free** out of `7.65 GB` total physical RAM |
| **Python Environment** | Python `3.15.2` (`backend\.venv\Scripts\python.exe`), Django `6.1.3`, Celery `5.7.0`, `redis` `8.2.0` |
| **PostgreSQL** | Not installed (`psql`/`pg_isready` absent), `127.0.0.1:5432` connection refused, `psycopg[binary]` not installed in local `.venv` |
| **Redis** | Not installed (`redis-cli`/`redis-server` absent), `127.0.0.1:6379` connection refused |

### Root Cause & Alternative Installation Paths
- **Root Cause:** Docker Desktop's WSL2 Linux engine (`docker-desktop`) is stopped and only `0.83 GB` of physical RAM is currently free on this `7.65 GB` host, preventing Docker Desktop / WSL2 VM startup without freeing memory or adjusting host resources. Per Day 11 rules, Windows system configuration was not modified and broken daemon startup was not retried repeatedly.
- **Alternative 1 (Free Host RAM + Start Docker Desktop):** Close memory-heavy desktop apps to free >= 2–3 GB RAM, launch Docker Desktop, then run `docker compose up -d --build`.
- **Alternative 2 (Native Windows Services without Docker):** Install PostgreSQL 16 (`winget install PostgreSQL.PostgreSQL.16`) and Memurai/Redis (`winget install Memurai.Memurai`), install `"psycopg[binary]>=3.2,<4.0"` in `backend\.venv`, and run `manage.py migrate` + `celery -A config worker --pool=solo` + `celery -A config beat`.
- **Alternative 3 (Linux / CI Staging Host):** Run `docker compose up -d --build` on a Linux VM or GitHub Actions runner with >= 4 GB free RAM.

---

## 2. Phase 2 — Docker Compose Configuration

Created reproducible local/staging container definitions:
- `backend/Dockerfile` (`python:3.12-slim`, installs `requirements.txt` + `psycopg[binary]>=3.2,<4.0`)
- `docker-compose.yml` containing 5 services:
  1. `postgres` (`postgres:16-alpine`, persistent `postgres_data` volume, `pg_isready` healthcheck)
  2. `redis` (`redis:7-alpine`, `--appendonly yes`, `redis_data` volume, `redis-cli ping` healthcheck)
  3. `backend` (Django `migrate` + `runserver 0.0.0.0:8000`, bound only to `127.0.0.1:8000`, healthcheck on `/api/v1/schema/`)
  4. `celery_worker` (`celery -A config worker --loglevel=info --concurrency=2`, `CELERY_TASK_ALWAYS_EAGER=False`)
  5. `celery_beat` (`celery -A config beat --loglevel=info`, `CELERY_TASK_ALWAYS_EAGER=False`)

**Validation:**
- `docker compose config --quiet` exited `0` (`docker-compose.yml syntax: VALID`).

**Security Guarantees in `docker-compose.yml`:**
- No hardcoded passwords (`${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}`, `env_file: .env`).
- PostgreSQL and Redis ports are **not exposed publicly** (accessible only inside `hcm_internal` bridge network).
- `ORACLE_HCM_ALLOW_LIVE: "false"` explicitly enforced in `backend`, `celery_worker`, and `celery_beat`.
- `restart: unless-stopped` and `condition: service_healthy` dependency ordering configured.

---

## 3. Phase 3–6 — Runtime Verification Results

### 3.1 PostgreSQL, Redis, Celery Worker, Celery Beat, Multi-Worker
- **PostgreSQL Runtime (`verify_postgres.py`, migrations, partial unique index under concurrency):** **Not tested** (no live PostgreSQL server).
- **Redis Live Broker (`PING`, Celery connection):** **Not tested** (no live Redis server).
- **Real Celery Worker & Beat Execution:** **Not tested** (no live Redis broker).
- **Multi-Worker Concurrency & Crash Recovery:** **Not tested** (requires live PostgreSQL + Redis + multiple worker processes).

### 3.2 Local Verification Suite (SQLite / Eager + Mocked External Calls)
| Check | Result | Notes |
|---|---|---|
| `docker compose config --quiet` | **PASS** | `docker-compose.yml syntax: VALID` |
| `python manage.py check` | **PASS** | `0 issues (0 silenced)` |
| `python manage.py makemigrations --check --dry-run` | **PASS** | `No changes detected` |
| `python manage.py test` | **PASS (69 passed, 1 skipped)** | `Ran 70 tests in 36.550s`; `CeleryRedisBrokerIntegrationTests` skipped (Redis offline) |
| `npm test -- --run` (`frontend`) | **PASS** | `1 passed (1)` |
| `npm run build` (`frontend`) | **PASS** | `✓ built in 501ms` |

---

## 4. Phase 7 — Security Verification

- `ORACLE_HCM_ALLOW_LIVE=false` preserved in `.env.example` and enforced in `docker-compose.yml`.
- No live Oracle Fusion HCM or production Gemini API calls executed.
- `.env` is excluded by `.gitignore` and not committed.
- No credentials or secrets present in `docker-compose.yml` or `backend/Dockerfile`.
- PostgreSQL and Redis have no public port bindings in `docker-compose.yml`.

---

## 5. Remaining Limitations & Next Steps to Achieve Full Live Verification

1. Free RAM / start Docker Desktop (or provision a Linux staging host) and run `docker compose up -d --build`.
2. Execute `docker compose exec backend python scripts/verify_postgres.py` and `docker compose exec backend python manage.py test` against PostgreSQL 16.
3. Verify `GET /api/v1/monitoring/summary/` reports `redis_available: true` and `active_workers >= 1`.
4. Trigger async sync (`POST /api/v1/data-sources/{id}/sync-async/`) and a due `SyncSchedule`, confirming real Celery Worker + Beat execution and multi-worker idempotency.
