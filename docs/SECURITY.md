# Security Architecture & Controls

## 1. Authentication & Authorization Model
- **JWT Authentication**: Stateless `Bearer` access tokens (8h lifetime) and refresh tokens (7d lifetime) via `djangorestframework-simplejwt`. Passwords are hashed using Django's PBKDF2-SHA256 password hashers and never exposed in serializers.
- **Role-Based Access Control (RBAC)**:
  - `ADMIN`: Full organization access, including `IntegrationSLAPolicy`, `WebhookEndpoint` management, and webhook secret rotation (`IsOrganizationAdminOrReadOnly`).
  - `ANALYST`: Read/write access to `DataSource`, `SyncSchedule`, `ValidationRule`, `ReconciliationJob`, and `AIInvestigation` (`IsAnalystOrAdminOrReadOnly`).
  - `VIEWER`: Strictly read-only access across organization dashboards, records, analytics, and reports.
- **API Throttling**: `AnonRateThrottle` (`100/minute`) and `UserRateThrottle` (`1000/minute`) configured in `REST_FRAMEWORK`.

## 2. Multi-Tenant Isolation Approach
- Every tenant-owned model includes an `organization` ForeignKey.
- All API ViewSets inherit `OrganizationScopedMixin` (`apps/accounts/mixins.py`), filtering `get_queryset()` to `request.user.organization` and binding `organization` on creation.
- Cross-tenant Foreign Key IDOR protection: `SyncScheduleSerializer` and `IntegrationSLAPolicySerializer` explicitly validate that referenced `DataSource` objects belong to `request.user.organization`.
- All CSV/PDF exports, analytics queries, and Celery background tasks filter strictly by `organization_id`.

## 3. Secret Management
- **Zero Hardcoded Secrets**: `DJANGO_SECRET_KEY`, `GEMINI_API_KEY`, `POSTGRES_PASSWORD`, `CELERY_BROKER_URL`, and Oracle credentials are read exclusively from environment variables.
- **DataSource Credential Masking**: `DataSourceSerializer` rejects sensitive keys (`password`, `secret`, `token`, `api_key`, `authorization`, `client_secret`) in `config_json` and masks any sensitive keys on output.
- **Webhook Secret Protection**: `WebhookEndpoint.signing_secret` is `write_only=True` and rotated via `POST /api/v1/webhooks/{id}/rotate-secret/` without returning the raw secret.

## 4. Integration & Webhook Security
- **Oracle Fusion HCM**: Read-only `OracleFusionHCMConnector` with `ORACLE_HCM_ALLOW_LIVE=false` default safety gate. Never logs credentials or performs mutations.
- **Gemini AI**: Server-side only (`GEMINI_API_KEY`). Read-only analysis with deterministic fallback when disabled or malformed.
- **Outbound Webhooks**:
  - HMAC-SHA256 payload signing (`X-HCM-Signature`) and constant-time verification (`hmac.compare_digest`).
  - SSRF protection (`validate_webhook_url`) blocking `localhost`, `.local`/`.internal`, IPv4/IPv6 private/loopback/link-local/unspecified/IPv4-mapped addresses, embedded URL credentials, non-HTTPS URLs in production (`not DEBUG`), and HTTP redirects (`allow_redirects=False`), with pre-delivery re-validation.
  - PII-free summary payloads only.
- **HttpOnly Cookie Migration Plan**: Currently JWT tokens are stored in `localStorage` for SPA/API compatibility; migrating refresh tokens to `HttpOnly; Secure; SameSite=Lax` cookies with Django CSRF tokens is planned for Phase 6.

## 5. Production Deployment Requirements & Known Limitations
- Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and PostgreSQL (`DB_ENGINE=postgresql`).
- When `DEBUG=False`, Django enforces `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_HSTS_SECONDS`, `SECURE_CONTENT_TYPE_NOSNIFF`, and `X_FRAME_OPTIONS="DENY"`.
- **Known Limitations**: Live Oracle Fusion HCM, live Gemini API, and distributed PostgreSQL + Redis + Celery Worker/Beat execution are not yet verified against live infrastructure on the development machine.
- **Distributed Task & Monitoring Safeguards (Day 10–13.2.8)**: Monitoring endpoints (`check_redis_health`, `check_celery_workers_health`) never expose broker URLs or credentials, and never report distributed workers as verified while `CELERY_TASK_ALWAYS_EAGER=True`. Stale `RUNNING` task recovery never auto-retries potentially in-flight tasks and records `AuditLog` entries scoped by organization. `_execute_tracked_task()` sanitizes URL credentials, auth headers (`Authorization`, `X-API-Key`, `X-Auth-Token`), JSON/query/KV secrets, and token prefixes via `_sanitize_error_detail()`, and wraps exceptions in `SanitizedTaskError` (raised outside the `except` context) so Celery result backends and worker logs never receive raw credential-bearing exception messages. `get_connector()` strictly validates `DataSource.SourceType` without falling back to `GenericRESTConnector`.
