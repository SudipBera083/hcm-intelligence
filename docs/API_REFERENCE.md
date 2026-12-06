# HCM Intelligence — API Reference

**Base URL:** `/api/v1/` (local default: `http://localhost:8000/api/v1/`)  
**Interactive OpenAPI Docs:** `/api/docs/` (Swagger UI), `/api/redoc/` (ReDoc), `/api/schema/` (OpenAPI 3 JSON/YAML)  
**Health Check:** `GET /api/health/` (unauthenticated, returns `{"status": "ok", "service": "hcm-intelligence-backend"}`)

**Authentication & Pagination Defaults:**
- All endpoints below require `Authorization: Bearer <access_token>` unless marked **Public**.
- Standard list endpoints use `PageNumberPagination` (`PAGE_SIZE = 20`) returning `{count, next, previous, results}`.
- Unauthenticated requests return `401 Unauthorized`; users without an `organization` return `403 Forbidden`; cross-tenant resource IDs return `404 Not Found`.

---

## 1. Authentication (`/api/v1/auth/`)

| Method | Endpoint | Auth / Permission | Request Body | Response / Error |
|---|---|---|---|---|
| `POST` | `/api/v1/auth/login/` | Public | `{username, password}` | `200`: `{access, refresh}` / `401` invalid credentials |
| `POST` | `/api/v1/auth/refresh/` | Public | `{refresh}` | `200`: `{access, refresh}` (rotation + blacklist enabled) / `401` |
| `POST` | `/api/v1/auth/logout/` | Authenticated | `{refresh}` | `205` (blacklists refresh token) / `400` |
| `POST` | `/api/v1/auth/register/` | Public | `{username, email, password, organization_name}` | `201`: `{user, access, refresh}` / `400` |
| `GET` | `/api/v1/auth/me/` | Authenticated | — | `200`: `{id, username, email, first_name, last_name, role, job_title, organization}` |

---

## 2. Organization & Tenant Isolation

Organization context is derived from `request.user.organization` via `OrganizationScopedMixin`. There is no separate `/organizations/` CRUD endpoint; organizations are provisioned via `/api/v1/auth/register/` or management commands (`generate_enterprise_demo`, `seed_demo_data`).

---

## 3. Data Sources (`/api/v1/data-sources/`)

Permission: `IsAnalystOrAdminOrReadOnly` (read for all org members; write/actions for `ADMIN` or `ANALYST`).

| Method | Endpoint | Parameters / Body | Response / Error |
|---|---|---|---|
| `GET` | `/api/v1/data-sources/` | Filter: `source_type`, `connection_status`, `is_active`; Search: `name`, `base_url` | Paginated `DataSource` list with `employee_count` & latest execution |
| `POST` | `/api/v1/data-sources/` | `{name, source_type, auth_type, base_url, credential_env_prefix, config_json}` | `201`: `DataSource` (`400` if sensitive credential keys detected) |
| `GET/PATCH/DELETE` | `/api/v1/data-sources/{id}/` | `DataSource` fields | `200`/`204`, `404` cross-tenant |
| `POST` | `/api/v1/data-sources/{id}/test-connection/` | — | `200`: `{success, connection_status, message, details}` (`400` unsupported connector) |
| `POST` | `/api/v1/data-sources/{id}/sync/` | — | `200`: `IntegrationExecution` telemetry |
| `POST` | `/api/v1/data-sources/{id}/sync-async/` | — | `202`: `{duplicate_prevented: false, task}` or `409`: `{duplicate_prevented: true, task}` |

---

## 4. Employees (`/api/v1/employees/`)

Read-only (`ReadOnlyModelViewSet`, `OrganizationScopedMixin`).

| Method | Endpoint | Parameters | Response |
|---|---|---|---|
| `GET` | `/api/v1/employees/` | Filter: `data_source`, `employment_status`, `department`; Search: `employee_number`, `external_record_id`, `full_name`, `email`, `department`; Ordering: `employee_number`, `full_name`, `hire_date`, `salary_amount`, `synced_at` | Paginated `EmployeeListSerializer` with `open_validation_issues` |
| `GET` | `/api/v1/employees/{id}/` | — | `EmployeeDetailSerializer` including nested `assignments` and `validation_results` |

---

## 5. Integrations & Monitoring (`/api/v1/`)

| Method | Endpoint | Parameters / Body | Response |
|---|---|---|---|
| `GET` | `/api/v1/executions/` | Filter: `data_source`, `status`; Ordering: `created_at`, `duration_ms`, `records_processed` | Paginated `IntegrationExecution` list |
| `POST` | `/api/v1/executions/{id}/retry/` | — | `200`: updated `IntegrationExecution` (`retry_count` incremented) |
| `POST` | `/api/v1/executions/{id}/sync-async/` | — | `202` or `409` `{duplicate_prevented, task}` |
| `GET` | `/api/v1/tasks/` | Filter: `task_name`, `status`; Search: `task_name`, `celery_task_id`, `idempotency_key` | Paginated `BackgroundTaskRun` list |
| `GET` | `/api/v1/monitoring/summary/` | — | `200`: `{running_tasks, pending_jobs, completed_tasks, failed_tasks, total_retries, avg_duration_ms, critical_alerts, last_successful_sync, redis_status}` |
| `GET` | `/api/v1/audit-logs/` | Filter: `action`, `resource_type`; Search: `action`, `resource_type`, `resource_id` | Paginated `AuditLog` list |
| `CRUD` | `/api/v1/sync-schedules/` | `IsAnalystOrAdminOrReadOnly` | Paginated `SyncSchedule` list / CRUD |
| `CRUD` | `/api/v1/webhooks/` | `IsOrganizationAdminOrReadOnly`; SSRF-validated URLs | Paginated `WebhookEndpoint` list / CRUD |
| `GET` | `/api/v1/webhook-deliveries/` | Read-only | Paginated `WebhookDelivery` list |

---

## 6. Validation (`/api/v1/`)

| Method | Endpoint | Parameters / Body | Response |
|---|---|---|---|
| `GET/POST/PATCH/DELETE` | `/api/v1/validation-rules/` | `IsAnalystOrAdminOrReadOnly`; Filter: `category`, `severity`, `is_active`; Search: `rule_code`, `name`, `target_field` | Paginated `ValidationRule` with `open_failure_count` |
| `POST` | `/api/v1/validation-rules/run-scan/` | `{data_source?}` (optional UUID) | `200`: `{records_scanned, failures_found, by_severity, by_rule, ...}` |
| `GET` | `/api/v1/validation-results/` | Filter: `severity`, `status`, `data_source`, `rule`; Search: `employee_identifier`, `error_description`, `field_name` | Paginated `ValidationResult` |
| `PATCH` | `/api/v1/validation-results/{id}/` | `{status}` (`OPEN`, `ACKNOWLEDGED`, `RESOLVED`) | `200`: updated `ValidationResult` |

---

## 7. Reconciliation & Identity Matching (`/api/v1/`)

| Method | Endpoint | Parameters / Body | Response |
|---|---|---|---|
| `GET` | `/api/v1/reconciliation-jobs/` | Filter: `status` | Paginated `ReconciliationJob` (`total_compared`, `matched_count`, `mismatch_count`, `missing_in_a_count`, `missing_in_b_count`, `duplicate_count`) |
| `POST` | `/api/v1/reconciliation-jobs/run/` | `{source_a, source_b, name?, field_mapping?}` | `201`: `ReconciliationJob` (`404` if either source is outside org) |
| `GET` | `/api/v1/reconciliation-results/` | Filter: `job`, `mismatch_type`, `severity`, `resolution_status`; Search: `employee_identifier`, `field_name` | Paginated `ReconciliationResult` |
| `PATCH` | `/api/v1/reconciliation-results/{id}/` | `{resolution_status}` | `200`: updated `ReconciliationResult` |
| `GET/PATCH` | `/api/v1/identity-matches/` | Filter: `match_type`, `review_status`, `source_a`, `source_b`; Search: `employee_identifier` | Paginated `EmployeeMatch` |
| `POST` | `/api/v1/identity-matches/resolve/` | `{source_a, source_b, match_fields?}` | `200`: identity resolution summary |

---

## 8. AI Investigations (`/api/v1/investigations/`)

| Method | Endpoint | Parameters / Body | Response |
|---|---|---|---|
| `GET` | `/api/v1/investigations/` | Filter: `target_type`, `status` | Paginated `AIInvestigation` list |
| `POST` | `/api/v1/investigations/` | `{title, target_type, target_id, issue_type, prompt_summary}` (`target_type` in `VALIDATION_RESULT`, `RECONCILIATION_RESULT`, `INTEGRATION_EXECUTION`, `GENERAL`) | `201`: `AIInvestigation` (`model_used="deterministic-evidence-analyzer"` when `GEMINI_API_KEY=""`) |

---

## 9. Dashboard, Executive Analytics & Demo Workflow (`/api/v1/`)

| Method | Endpoint | Parameters | Response |
|---|---|---|---|
| `GET` | `/api/v1/dashboard/summary/` | — | `200`: `organization`, `kpis`, `quality_breakdown`, `validation_by_severity`, `mismatches_by_type`, `latest_reconciliation`, `integration_health`, `recent_investigations`, `quality_history`, `recent_activities`, `ai_enabled` |
| `GET` | `/api/v1/analytics/executive/` | Query: `data_source?`, `start_date?`, `end_date?` | `200`: `kpis`, `data_quality`, `integration_analytics`, `sla_monitoring`, `root_cause_analytics`, `highest_risk_discrepancies`, `historical_quality_trend` |
| `GET` | `/api/v1/demo/workflow/` | — | `200`: `organization`, `safety`, `summary`, `stages` (`NOT_STARTED`/`RUNNING`/`COMPLETED`/`FAILED`/`NEEDS_ATTENTION`), `sources`, `sync_tasks`, `validation_breakdown`, `latest_reconciliation`, `recent_investigations`, `sample_targets` |

---

## 10. Reports (`/api/v1/reports/`)

| Method | Endpoint | Path Param (`report_type`) | Response |
|---|---|---|---|
| `GET` | `/api/v1/reports/export/{report_type}/` | `employees`, `validations`, `reconciliations`, `executions` | `200` `text/csv` attachment (formula-injection sanitized) / `404` unsupported type |
| `GET` | `/api/v1/reports/pdf/{report_type}/` | `executive-quality`, `reconciliation`, `validation`, `integration-health`, `ai-investigation` | `200` `application/pdf` attachment / `404` unsupported type |
