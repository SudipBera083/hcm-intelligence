# Security Architecture & Controls

## 1. Organization-Level Data Isolation
Every tenant-owned model includes an `organization` ForeignKey. All API ViewSets inherit `OrganizationScopedMixin` (`apps/accounts/mixins.py`), which:
- Filters `get_queryset()` to `request.user.organization`.
- Forces `organization=request.user.organization` on `perform_create()`.
- Rejects unauthenticated requests or users without an assigned organization.

## 2. Credential & Secret Handling
- **No Hardcoded Secrets**: `DJANGO_SECRET_KEY`, `GEMINI_API_KEY`, `POSTGRES_PASSWORD`, and Oracle HCM credentials are read exclusively from environment variables.
- **DataSource Credential Masking**: `DataSourceSerializer` validates `config_json` and rejects sensitive keys (`password`, `secret`, `token`, `api_key`, `authorization`, `client_secret`), and recursively masks any sensitive keys on serialization.
- **Oracle Fusion HCM Safety**: `OracleFusionHCMConnector` reads credentials exclusively from `<PREFIX>_BASE_URL`, `<PREFIX>_USERNAME`, and `<PREFIX>_PASSWORD` environment variables and performs strictly read-only `GET` requests.

## 3. AI Safety Guardrails
- `GeminiInvestigationService` is optional and read-only.
- It never executes mutations in external HR systems.
- Prompts instruct the model to separate **Confirmed Facts** (directly observed in the JSON evidence) from **Possible Causes** (hypotheses).
- When `GEMINI_API_KEY` is unset, a deterministic local analyzer processes only observed database evidence.

## 4. Audit Logging & Webhook Security
Security-relevant actions (data source creation/testing/syncing, validation scans, reconciliation runs, identity resolution, and CSV/PDF report exports) are recorded in `AuditLog`. Outbound webhooks sign payloads using HMAC-SHA256 (`X-HCM-Signature`), enforce timeouts, never expose `signing_secret` in API responses, and omit employee PII and credentials from event payloads.
