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
