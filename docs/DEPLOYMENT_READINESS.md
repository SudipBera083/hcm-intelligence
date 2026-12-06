# HCM Intelligence — Security, Deployment Architecture & Operations

This document details the production configuration validation, security controls, low-cost vs. production deployment architectures, and operational runbooks for **HCM Intelligence**.

---

## 1. Environment & Production Configuration Hardening

`backend/config/settings.py` enforces `validate_production_settings()` whenever `DJANGO_DEBUG=False`:
- Rejects missing, placeholder (`dev-only-...`, `change-me-...`), or `<32`-character `DJANGO_SECRET_KEY` (`ImproperlyConfigured`).
- Rejects empty or wildcard (`*`) `DJANGO_ALLOWED_HOSTS`.
- Rejects empty or placeholder (`change-me`) `POSTGRES_PASSWORD` when `DB_ENGINE=postgresql`.
- Enables `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_HSTS_SECONDS=31536000`, `SECURE_HSTS_INCLUDE_SUBDOMAINS=True`, and `SECURE_HSTS_PRELOAD=True`.

| Variable | Local Dev Default | Production Requirement |
|---|---|---|
| `DJANGO_SECRET_KEY` | Dev fallback (only when `DEBUG=True`) | Strong >=32-char random secret (enforced) |
| `DJANGO_DEBUG` | `True` | `False` |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Explicit production domain(s), no `*` |
| `DB_ENGINE` | `sqlite` | `postgresql` (PostgreSQL 16+) |
| `POSTGRES_*` | `localhost:5432` | Managed PostgreSQL with TLS & non-placeholder password |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,...` | Explicit HTTPS frontend origin(s) |
| `CSRF_TRUSTED_ORIGINS` | `""` | Explicit HTTPS origin(s) |
| `CELERY_TASK_ALWAYS_EAGER` | `True` | `False` with Redis 7+ broker & Celery Worker/Beat |
| `ORACLE_HCM_ALLOW_LIVE` | `false` | `false` unless explicitly authorized |
| `GEMINI_API_KEY` | `""` | Optional; empty enables deterministic fallback |

---

## 2. Deployment Architecture Comparison

| Tier | Frontend | Backend API | Database | Broker / Cache | Workers / Beat | Cost & Limitations |
|---|---|---|---|---|---|---|
| **Local Dev** | Vite dev/preview | Django `runserver` | SQLite (`db.sqlite3` or `SQLITE_DB_PATH`) | `LocMemCache` (`CELERY_TASK_ALWAYS_EAGER=True`) | In-process eager | $0; single-process only |
| **CI Infrastructure** | Vite build + Vitest | Django test runner | PostgreSQL 16 service | Redis 7 service | 2 Celery workers + Beat | $0 (GitHub Actions); ephemeral |
| **Low-Cost Demo** | Static CDN (Vercel/Cloudflare/Netlify free tier) | Single container (Render/Fly/Railway starter) | Managed PostgreSQL | Managed Redis | Combined/single worker + Beat | ~$0–$15/mo; sleep/cold-starts on free tiers |
| **Production-Grade** | CDN + WAF + HTTPS | Gunicorn/WSGI behind TLS LB (2+ replicas) | Managed PostgreSQL 16 (Multi-AZ + PITR backups) | Managed Redis 7 (TLS + persistence) | Dedicated Celery Workers + singleton Beat | Paid cloud infra; HA, backups & APM required |

> **Container Note:** `backend/Dockerfile` uses a multi-stage `python:3.12-slim` build, non-root `appuser` (`uid 1001`), `STOPSIGNAL SIGTERM`, and `exec gunicorn config.wsgi:application` with environment-driven `WEB_CONCURRENCY`, `GUNICORN_TIMEOUT`, `GUNICORN_GRACEFUL_TIMEOUT`, and `GUNICORN_BIND`.

---

## 3. Operational Runbooks & Migration Strategy

- **Migration Strategy (Single-Instance vs. Multi-Replica):**
  - `docker-compose.yml` uses a dedicated one-shot `migrate` service (`restart: "no"`, `python manage.py migrate --noinput`) before `backend`, `celery_worker`, and `celery_beat` start.
  - This prevents concurrent migration execution when scaling `backend` to multiple replicas. In Kubernetes/ECS, execute migrations as a pre-deploy Job/one-off task before rolling out new Gunicorn pods.
- **Startup:** Run `python manage.py migrate --noinput` (via the `migrate` job/service), verify `python manage.py check`, start Gunicorn/API, Celery Worker (`celery -A config worker --loglevel=info`), and singleton Celery Beat (`celery -A config beat --loglevel=info`). Verify `/api/health/ready/` returns `200`.
- **Shutdown:** Send `SIGTERM` to Celery workers (allows in-flight tasks to complete cleanly), stop Beat, then drain API workers.
- **Failed Task / Sync Recovery:** Inspect `GET /api/v1/monitoring/summary/` and `GET /api/v1/tasks/?status=FAILED`; review sanitized `error_message`; retry failed executions via `POST /api/v1/executions/<id>/retry/`. Stale `RUNNING` tasks past `TASK_STALE_RUNNING_SECONDS` (`1800s`) are recovered by `recover_stale_running_tasks()`.
- **Database Backup & Restore (PostgreSQL):** Schedule daily `pg_dump -Fc` or managed snapshots with PITR; verify restoration quarterly into an isolated staging database before running `manage.py migrate`.
- **Secret Rotation:** Rotate `DJANGO_SECRET_KEY` (invalidates existing sessions/JWTs), `POSTGRES_PASSWORD`, and webhook signing secrets (`WebhookEndpoint.secret`) during maintenance windows without committing values to `.env.example` or VCS.

---

## 4. Deployment Readiness Checklist

| Control / Requirement | Classification | Evidence |
|---|---|---|
| Production env fail-fast (`validate_production_settings`) | **Implemented & Tested** | `config/tests_production_config.py` |
| Ruff, ESLint, `tsc`, Vitest, Django tests (`95%` cov) | **Implemented & Tested** | Local runs + `.github/workflows/ci.yml` |
| Browser E2E + PDF content & secret-leakage checks | **Implemented & Tested** | `frontend/e2e/enterprise-demo.spec.ts` (9/9 pass) |
| PostgreSQL 16 + Redis 7 + Celery Worker/Beat | **Verified in CI** | `.github/workflows/infrastructure-integration.yml` |
| Frontend `npm audit` | **Implemented & Tested** | `0 vulnerabilities` |
| Backend `pip-audit` & `.github/workflows/security.yml` | **Implemented & Tested** | `43` prod packages scanned, `0 vulnerabilities` |
| Production WSGI (`gunicorn`) & non-root `Dockerfile` | **Implemented (Not Locally Built)** | Multi-stage `python:3.12-slim`, `appuser`, `exec gunicorn` |
| Liveness (`/api/health/live/`) & Readiness (`/api/health/ready/`) | **Implemented & Tested** | `config/health.py`, `config/tests_health.py` |
| Live Oracle HCM / Gemini / Managed Cloud Infra | **Not Implemented / Disabled** | `ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""` |
