# API Documentation

HCM Intelligence exposes a versioned REST API under `/api/v1/` with interactive OpenAPI 3 documentation.

- **Swagger UI:** `/api/docs/`
- **ReDoc:** `/api/redoc/`
- **OpenAPI Schema:** `/api/schema/`
- **Health Check:** `GET /api/health/` (unauthenticated)

All `/api/v1/` endpoints (except `/auth/login/`, `/auth/refresh/`, `/auth/register/`) require a JWT Bearer token:

```http
Authorization: Bearer <access_token>
```

## Authentication (`/api/v1/auth/`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register/` | Register a new `Organization` and initial `ADMIN` user |
| `POST` | `/api/v1/auth/login/` | Obtain JWT `access` and `refresh` tokens |
| `POST` | `/api/v1/auth/refresh/` | Refresh an expired `access` token |
| `GET` | `/api/v1/auth/me/` | Retrieve authenticated user profile and organization |

## Data Sources & Monitoring (`/api/v1/`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET, POST` | `/api/v1/data-sources/` | List or register HRIS data sources (credentials masked/env-referenced) |
| `POST` | `/api/v1/data-sources/{id}/test-connection/` | Test connector connectivity and update `connection_status` |
| `POST` | `/api/v1/data-sources/{id}/sync/` | Execute sync and record an `IntegrationExecution` telemetry entry |
| `GET` | `/api/v1/executions/` | List integration executions (`status`, `duration_ms`, `records_processed`) |
| `POST` | `/api/v1/executions/{id}/retry/` | Retry an execution and increment `retry_count` |
| `GET` | `/api/v1/audit-logs/` | Read-only organization audit trail |

## Employee Records (`/api/v1/employees/`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/employees/` | Paginated, searchable, filterable employee listing (`data_source`, `employment_status`, `department`) |
| `GET` | `/api/v1/employees/{id}/` | Detailed employee record including `assignments` and `validation_results` |

## Data Quality, Reconciliation & AI (`/api/v1/`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/dashboard/summary/` | KPIs, 4-pillar `quality_breakdown`, severity/mismatch distributions, integration health |
| `GET, POST, PATCH` | `/api/v1/validation-rules/` | Configure organization validation rules |
| `POST` | `/api/v1/validation-rules/run-scan/` | Run validation engine across all employees (or a specific `data_source`) |
| `GET, PATCH` | `/api/v1/validation-results/` | List or triage (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`) validation failures |
| `GET` | `/api/v1/reconciliation-jobs/` | List cross-system reconciliation jobs |
| `POST` | `/api/v1/reconciliation-jobs/run/` | Run reconciliation between `source_a` and `source_b` |
| `GET, PATCH` | `/api/v1/reconciliation-results/` | List or update resolution status of mismatches |
| `GET, PATCH` | `/api/v1/identity-matches/` | List or manually review (`CONFIRMED`, `REJECTED`) identity matches |
| `POST` | `/api/v1/identity-matches/resolve/` | Run identity resolution between `source_a` and `source_b` |
| `GET, POST` | `/api/v1/investigations/` | List or trigger read-only AI/deterministic root-cause investigations |
| `GET` | `/api/v1/reports/export/{type}/` | Download CSV export (`employees`, `validations`, `reconciliations`, `executions`) |
