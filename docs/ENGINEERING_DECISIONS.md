# HCM Intelligence — Engineering Decisions

This document records the core architectural decisions implemented in **HCM Intelligence**, including trade-offs and current limitations.

---

## 1. Django + Django REST Framework (Backend)
- **Problem:** Enterprise HR data quality requires relational integrity, effective-dated schemas, migrations, admin observability, and strict tenant-scoped REST APIs.
- **Chosen Approach:** Django + DRF with `drf-spectacular` OpenAPI generation and `SimpleJWT`.
- **Alternatives Considered:** FastAPI + SQLAlchemy; Node.js/NestJS.
- **Trade-offs:** Faster schema evolution, built-in migration safety (`makemigrations --check`), and mature ORM transaction primitives (`select_for_update`), at the cost of synchronous WSGI request handling by default.
- **Current Limitations:** Heavy endpoints (`run-scan`, `reconciliation-jobs/run`) run synchronously today and should be offloaded to Celery for >100k-employee tenants.

## 2. React + TypeScript (Frontend)
- **Problem:** Evaluators and HR operations teams need an interactive dashboard, guided `/demo` workflow, and filterable discrepancy triage UI.
- **Chosen Approach:** React + TypeScript (strict mode) + Vite + Tailwind CSS + Recharts.
- **Alternatives Considered:** Server-rendered Django templates + HTMX; Next.js SSR.
- **Trade-offs:** Clean SPA separation against `/api/v1/`, strong compile-time type safety (`tsc --noEmit`), and fast Vitest/Playwright feedback loops, without SSR SEO complexity (unnecessary behind JWT auth).
- **Current Limitations:** Client-side bundle relies on static hosting/CDN in production; no server-side rendering.

## 3. Celery + Redis (Background Tasks & Caching)
- **Problem:** Connector syncs and scheduled polling cannot block HTTP requests and must survive transient network/broker failures.
- **Chosen Approach:** Celery workers + Celery Beat with Redis 7 broker/result backend and `build_cache_config()` switching to `RedisCache` when eager mode is off.
- **Alternatives Considered:** Django-Q2; AWS SQS + Lambda; synchronous-only endpoints.
- **Trade-offs:** Portable across local Docker Compose and cloud VMs, with native periodic scheduling (Beat) and retry backoff; adds Redis + worker operational surface.
- **Current Limitations:** Local `runserver` defaults to `CELERY_TASK_ALWAYS_EAGER=True`; distributed worker behavior requires Redis + Celery processes.

## 4. PostgreSQL 16 (Primary Relational Store)
- **Problem:** Multi-tenant HR data and partial unique constraints on active background tasks require strict SQL types, row-level locking, and ACID guarantees.
- **Chosen Approach:** PostgreSQL 16 in production/Docker/CI, with SQLite fallback for zero-setup local evaluation.
- **Alternatives Considered:** MySQL; document stores (MongoDB).
- **Trade-offs:** Supports partial unique indexes (`condition=Q(status__in=...)`), `select_for_update(skip_locked=True)`, and strict `VARCHAR`/NUL-byte enforcement; requires maintaining SQLite-vs-PostgreSQL parity in tests.
- **Current Limitations:** Local workstation runs without Docker Desktop rely on SQLite, so PostgreSQL-specific behavior is verified via CI.

## 5. Docker Compose & Multi-Stage Hardened Dockerfile
- **Problem:** Evaluators and operators need reproducible multi-service deployment (PostgreSQL, Redis, migrations, Gunicorn, Celery Worker, Celery Beat).
- **Chosen Approach:** Multi-stage `python:3.12-slim` `backend/Dockerfile` running as non-root `appuser` (`uid 1001`) with `exec gunicorn` + separate one-shot `migrate` service in `docker-compose.yml`.
- **Alternatives Considered:** Running `migrate` inside the web entrypoint; single-stage root container.
- **Trade-offs:** Prevents concurrent migration races across replicas and reduces container attack surface; adds Compose/orchestration dependency.
- **Current Limitations:** `docker-compose.yml` is validated in CI (`docker-build.yml`), not yet deployed to a managed cloud cluster.

## 6. Structured AI Investigation + Deterministic Fallback
- **Problem:** Raw LLM prompts over HR data risk hallucinations and fail completely when no API key is configured.
- **Chosen Approach:** `gather_investigation_evidence()` queries DB facts first, separates `confirmed_facts` from `possible_causes`, validates Gemini JSON output, and falls back to `deterministic-evidence-analyzer` when `GEMINI_API_KEY=""` or an API/JSON error occurs.
- **Alternatives Considered:** Direct ungrounded LLM chat; no AI analysis.
- **Trade-offs:** Zero-cost, deterministic, hallucination-resistant evaluation out of the box; deterministic fallback is rule-based rather than generative natural language.
- **Current Limitations:** Live Gemini API latency and output quality with real `GEMINI_API_KEY` remain unverified externally.

## 7. Idempotent Task Processing
- **Problem:** Rapid double-clicks or overlapping Beat schedules can trigger duplicate syncs and corrupt counts.
- **Chosen Approach:** `dispatch_background_task()` combines `select_for_update()` with a partial unique DB constraint on active task statuses (`PENDING`, `RUNNING`), returning `409 Conflict` on duplicates.
- **Alternatives Considered:** Redis-only distributed locks (`SETNX`); application-level boolean flags.
- **Trade-offs:** Race-safe at the database transaction level without lock-expiry drift; tied to DB unique-constraint semantics.
- **Current Limitations:** Requires periodic stale-task recovery (`recover_stale_running_tasks`) if a worker dies mid-execution without updating status.

## 8. Multi-Tenant Isolation
- **Problem:** HR records and discrepancy findings must never leak across organizations.
- **Chosen Approach:** `OrganizationScopedMixin` + serializer cross-tenant FK checks + JWT user-org binding.
- **Alternatives Considered:** Separate PostgreSQL schema per tenant (`django-tenants`).
- **Trade-offs:** Simpler migrations and pooled connections with strong query-layer enforcement; requires discipline to use `OrganizationScopedMixin` on every new viewset/view.
- **Current Limitations:** No superuser cross-org switcher UI is exposed.

## 9. CSV Export Security
- **Problem:** Untrusted HR fields (`=CMD()`, `+1`, `\x00=IMPORTXML`) can trigger spreadsheet formula injection when opened in Excel/Sheets.
- **Chosen Approach:** `sanitize_csv_cell()` neutralizes leading formula triggers (`=`, `+`, `-`, `@`, `\t`, `\r`) even after leading whitespace or ASCII control characters (`ord < 32`), while preserving numeric types (including negative salaries).
- **Alternatives Considered:** Stripping all punctuation or quoting every cell as text.
- **Trade-offs:** Preserves numeric formatting for BI/accounting while neutralizing formula execution; intentionally preserves control bytes such as `\x00` inside the `'...'`-prefixed string in memory.
- **Current Limitations:** Streaming response (`StreamingHttpResponse`) is planned for >100k-row exports.
