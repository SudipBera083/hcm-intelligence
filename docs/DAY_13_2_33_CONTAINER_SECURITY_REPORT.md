# Day 13.2.33 — Production Container Hardening & Security CI Report

**Project:** HCM Intelligence  
**Milestone:** Day 13.2.33 — Production Container Hardening & Security CI  
**Date:** 2026-12-06  
**Verdict:** **PRODUCTION CANDIDATE** *(All application, container-definition, health/readiness, and dependency-audit gates verified; Docker image build/runtime not locally executed due to offline Docker daemon; managed PostgreSQL/Redis/TLS infrastructure remains unprovisioned)*

---

## 1. Previous vs. Updated Container Architecture

- **Previous (`backend/Dockerfile`):** Single-stage `python:3.12-slim`, running as `root`, no `.dockerignore`, no `STOPSIGNAL`, no `HEALTHCHECK`, and `CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]`.
- **Updated (`backend/Dockerfile` & `backend/.dockerignore`):**
  - Multi-stage `python:3.12-slim` (`builder` -> `runtime`) installing production-only dependencies (`requirements.txt` + `psycopg[binary]`) into `/opt/venv`.
  - Non-root execution as `appuser` (`uid 1001`, `appgroup` `gid 1001`).
  - `backend/.dockerignore` excludes `.venv/`, `.env`, `db.sqlite3`, `.coverage`, `htmlcov/`, `.ruff_cache/`, and `__pycache__/`.
  - `STOPSIGNAL SIGTERM` and `exec gunicorn config.wsgi:application` for direct signal delivery and graceful shutdown.
  - `HEALTHCHECK` probing `/api/health/`.

---

## 2. Gunicorn Configuration

- Added `gunicorn>=23.0,<26.0` (`gunicorn==25.3.0`) to `backend/requirements.txt`.
- Environment-driven defaults: `WEB_CONCURRENCY=2`, `GUNICORN_TIMEOUT=60`, `GUNICORN_GRACEFUL_TIMEOUT=30`, `GUNICORN_BIND=0.0.0.0:8000`.
- Updated `docker-compose.yml` `backend` service `command` to run `migrate --noinput` followed by `exec gunicorn` and updated its `healthcheck` to `/api/health/ready/`.

---

## 3. Dependency Security Scanning (`pip-audit` & `npm audit`)

- Added `pip-audit>=2.9,<3.0` (`pip-audit==2.10.1`) to `backend/requirements-dev.txt`.
- Created `.github/workflows/security.yml` running:
  - `pip-audit -r requirements.txt --format json --output pip-audit-report.json --strict` (uploads JSON artifact; fails CI on unresolved vulnerabilities).
  - `npm audit --audit-level=high` on frontend dependencies.
- **Local Scan Results:**
  - `pip-audit -r requirements.txt`: **43 direct + transitive packages scanned — 0 known vulnerabilities found** (`EXIT:0`).
  - `npm audit`: **0 vulnerabilities**.

---

## 4. Health & Readiness Checks (`backend/config/health.py`)

- **Liveness (`GET /api/health/`, `GET /api/health/live/`):** Anonymous, zero DB/Redis queries, returns `200` `{"status": "ok", "service": "hcm-intelligence-backend"}`.
- **Readiness (`GET /api/health/ready/`):** Anonymous, verifies DB connectivity (`SELECT 1`) and `check_redis_health()`:
  - `CELERY_TASK_ALWAYS_EAGER=True`: returns `200` `{"status": "ready", "checks": {"database": "ok", "redis": "skipped_eager"}}`.
  - `CELERY_TASK_ALWAYS_EAGER=False` + Redis reachable: returns `200` `{"status": "ready", "checks": {"database": "ok", "redis": "ok"}}`.
  - Redis unavailable when required: returns `503` `{"status": "degraded", "checks": {"database": "ok", "redis": "unavailable"}}`.
  - Database unavailable: returns `503` `{"status": "unavailable", "checks": {"database": "unavailable", "redis": ...}}` without leaking hostnames, credentials, or stack traces.

---

## 5. Verification Status

| Check | Status | Evidence |
|---|---|---|
| Ruff lint & format check | **Tested Locally** | 101 files clean |
| Django `check` & `makemigrations --check` | **Tested Locally** | 0 issues |
| Backend test suite & coverage | **Tested Locally** | **152 tests (151 passed, 1 skipped), 95% coverage** (`config/health.py`: `100%`) |
| `pip-audit -r requirements.txt` | **Tested Locally** | 43 packages, **0 vulnerabilities** |
| Frontend ESLint, `tsc`, Vitest, Vite build | **Tested Locally** | 0 lint/TS errors, **20 files / 82 tests passed**, build in `597ms` |
| `npm audit` | **Tested Locally** | **0 vulnerabilities** |
| Git whitespace check (`git diff --check`) | **Tested Locally** | Clean (`EXIT:0`) |
| PostgreSQL 16 + Redis 7 + Celery Workers/Beat | **Verified in CI** | `.github/workflows/infrastructure-integration.yml` |
| Docker image build & Compose runtime | **Not Runtime-Verified Locally** | Local Docker Desktop daemon offline (`docker info` exited 1) |

---

## 6. Remaining Infrastructure Blockers & Known Limitations

1. Local Docker image build (`docker build`) and Compose startup (`docker compose up`) were not executed locally because the Docker daemon is not running on the workstation.
2. Managed PostgreSQL 16 (with backups/PITR), Redis 7, TLS ingress/load balancing, and external APM/structured logging remain unprovisioned.
3. External integrations remain disabled (`ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""`).
