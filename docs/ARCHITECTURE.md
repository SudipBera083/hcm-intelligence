# Architecture Overview

HCM Intelligence is an enterprise HR data quality, cross-system reconciliation, and integration intelligence platform built with a decoupled backend and frontend architecture.

## System Topology

```
+-----------------------+         REST / JWT (HTTPS)        +-------------------------------+
|   React + TypeScript  | <-------------------------------> |   Django REST Framework API   |
|   Vite + Tailwind     |                                   |   (config/ + 4 modular apps)  |
+-----------------------+                                   +---------------+---------------+
                                                                            |
          +-----------------------------------------------------------------+
          |                               |                                 |
          v                               v                                 v
+-------------------+         +-----------------------+         +-----------------------+
|  PostgreSQL /     |         |  Connector Layer      |         |  Gemini AI Service    |
|  SQLite (Dev)     |         |  - Mock HRIS          |         |  (Optional, Env Key)  |
+-------------------+         |  - Generic REST       |         |  + Deterministic      |
                              |  - Oracle HCM (RO)    |         |    Evidence Fallback  |
                              +-----------------------+         +-----------------------+
```

## Backend Structure (`backend/`)

- `config/`: Core Django settings, Celery app (`celery.py`), JWT configuration, CORS, `drf-spectacular` OpenAPI schema, and root URL routing.
- `apps/accounts/`: Multi-tenant `Organization` and custom `User` model, JWT authentication endpoints, and `OrganizationScopedMixin` enforcing strict tenant isolation.
- `apps/integrations/`: `DataSource`, `IntegrationExecution`, `BackgroundTaskRun`, `SyncSchedule`, `WebhookEndpoint`, `WebhookDelivery`, `AuditLog`, Celery tasks (`tasks.py`), HMAC webhook engine (`webhooks.py`), and connector abstraction.
- `apps/employees/`: Normalized `Employee` and `Assignment` models, search/filter/pagination API, and the `seed_demo_data` synthetic dataset command.
- `apps/quality/`: Core intelligence engines in `services/`:
  - `identity_resolution.py` — Exact ID & configurable field matching, intra-source duplicate detection, missing record detection.
  - `validation_engine.py` — Configurable rule evaluation across employee and assignment records.
  - `reconciliation_engine.py` — Cross-system comparison across salary, department, status, effective date, email, and name.
  - `scoring_engine.py` — Transparent 4-pillar quality scoring (Completeness 25%, Validity 30%, Uniqueness 20%, Consistency 25%).
  - `analytics_engine.py` — Enterprise quality analytics, historical drift tracking (`DataDriftRecord`), integration analytics, SLA compliance (`IntegrationSLAPolicy`), deterministic root-cause grouping, and transparent 0–100 risk scoring.
  - `ai_service.py` — Evidence-gathering Gemini integration with deterministic fallback.

## Frontend Structure (`frontend/src/`)

- `api/client.ts`: Axios instance with automatic JWT `Authorization` header injection and refresh token handling.
- `context/`: `AuthContext`, `ThemeContext` (dark/light persistence), and `ToastContext`.
- `components/`: Reusable UI primitives (`SidebarLayout`, `StatusBadge`, `EmptyState`, `LoadingState`).
- `pages/`: `DashboardPage`, `DataSourcesPage`, `EmployeesPage`, `LoginPage`, and `ModulePages` (`ValidationPage`, `ReconciliationPage`, `AIInvestigationPage`, `MonitoringPage`, `ReportsPage`).

## Day 10 Distributed Task Reliability Architecture
- **Transaction-Safe Idempotency**: `dispatch_background_task()` reserves `BackgroundTaskRun` inside `transaction.atomic()` with `select_for_update()` and a DB-enforced partial `UniqueConstraint` (`uniq_active_task_idempotency_per_org`) on `(organization, idempotency_key)` for `PENDING`/`RUNNING`/`RETRYING` states, dispatching to Celery only after commit.
- **Periodic Beat Dispatcher**: `CELERY_BEAT_SCHEDULE` invokes `task_dispatch_due_schedules` to claim due `SyncSchedule` records via `select_for_update(skip_locked=...)` and enqueue `task_run_scheduled_sync` asynchronously.
- **Worker Health & Stale Recovery**: `MonitoringSummaryView` exposes separate `pending_tasks`, `running_tasks`, `retrying_tasks`, `redis_available`, and cached `active_workers` (`check_celery_workers_health()`). `recover_stale_running_tasks()` safely transitions stale `RUNNING` tasks to `FAILED` with `AuditLog` tracking.
- **Intelligent Exception Classification & Hardened Lifecycle (Day 13.2.5–13.2.8)**: `classify_task_exception()` in `apps/integrations/tasks.py` separates permanent failures (`ObjectDoesNotExist`, `InvalidTaskConfigurationError`, invalid identifiers, permanent filesystem/Redis auth errors, HTTP 400/401/403/404/405/410/413/414/415/422) — failing fast with `retry_count=0` and `AuditLog(action="BACKGROUND_TASK_PERMANENT_FAILURE")` — from transient failures (`ConnectionError`, `TimeoutError`, `RedisError`, HTTP 408/409/429/5xx) which retain bounded retries (`max_retries=task_run.max_retries` with `MaxRetriesExceededError` safety). `_execute_tracked_task()` protects terminal `COMPLETED`/`FAILED` states via transactional locking and wraps propagated exceptions in `SanitizedTaskError`. `get_connector()` enforces explicit `DataSource.SourceType` validation across both API views and Celery tasks.
