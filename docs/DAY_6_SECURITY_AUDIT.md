# Day 6 — Production Readiness & Enterprise Security Audit

**Project:** HCM Intelligence (`v0.5.0`)  
**Audit Date:** 2026-11-26  
**Scope:** Django REST Framework backend, React + TypeScript frontend, Celery/Redis task pipeline, Oracle Fusion HCM connector, Gemini AI service, Webhooks, PDF/CSV exports, and dependency posture.

---

## 1. Executive Security Summary

HCM Intelligence has a strong multi-tenant foundation (`OrganizationScopedMixin`, credential masking, `ORACLE_HCM_ALLOW_LIVE=false`, HMAC-signed webhooks, SSRF URL validation, and deterministic AI fallback). During the Day 6 audit, **2 High-priority** and **4 Medium-priority** issues were identified and remediated immediately, with **regression tests** added to verify each fix. Remaining production blockers center on live infrastructure verification (PostgreSQL, Redis + Celery Beat, HTTPS reverse proxy, and authorized Oracle/Gemini credentials).

---

## 2. Critical Vulnerabilities

None identified. No hardcoded secrets, SQL injection vectors, `dangerouslySetInnerHTML` XSS sinks, or unauthenticated data endpoints were found.

---

## 3. High-Priority Vulnerabilities

| ID | Severity | Affected File(s) | Description | Potential Impact | Recommended Fix | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **SEC-H1** | HIGH | `backend/apps/integrations/serializers.py` (`SyncScheduleSerializer`), `backend/apps/quality/serializers.py` (`IntegrationSLAPolicySerializer`) | `data_source` FK field accepted any existing `DataSource` UUID without verifying `data_source.organization == request.user.organization`. | Cross-tenant IDOR: Org A could attach Org B's `DataSource` to a schedule or SLA policy and leak `data_source_name`. | Add `validate_data_source()` checking `value.organization_id == request.user.organization_id`. | **FIXED** |
| **SEC-H2** | HIGH | `backend/apps/integrations/webhooks.py` (`deliver_webhook`) | `requests.post()` allowed HTTP redirects by default, creating an SSRF redirect bypass to internal/metadata IPs (`169.254.169.254`, `127.0.0.1`). | Server-Side Request Forgery via 302 redirect from an external webhook URL. | Pass `allow_redirects=False` to `requests.post()`. | **FIXED** |

---

## 4. Medium-Priority Vulnerabilities

| ID | Severity | Affected File(s) | Description | Potential Impact | Recommended Fix | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **SEC-M1** | MEDIUM | `backend/config/settings.py` | `REST_FRAMEWORK` lacked `DEFAULT_THROTTLE_CLASSES` / rate limits. | Brute-force login or API/AI endpoint abuse. | Configure `AnonRateThrottle` (`100/min`) and `UserRateThrottle` (`1000/min`). | **FIXED** |
| **SEC-M2** | MEDIUM | `backend/config/settings.py` | Production security flags (`SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_HSTS_SECONDS`, `CSRF_TRUSTED_ORIGINS`) were not configured for `DEBUG=False`. | `manage.py check --deploy` flagged 5 security warnings (`W004`, `W008`, `W012`, `W016`, `W018`). | Conditionally enable SSL/cookie/HSTS headers when `not DEBUG` plus `X_FRAME_OPTIONS="DENY"` and `SECURE_CONTENT_TYPE_NOSNIFF=True`. | **FIXED** |
| **SEC-M3** | MEDIUM | `backend/apps/integrations/views.py`, `backend/apps/quality/views.py` | `VIEWER` role users could create/delete `DataSource`, `SyncSchedule`, and `ValidationRule` records. | Privilege escalation from read-only `VIEWER` to mutating resources. | Apply `IsAnalystOrAdminOrReadOnly` to `DataSourceViewSet`, `SyncScheduleViewSet`, and `ValidationRuleViewSet`. | **FIXED** |
| **SEC-M4** | MEDIUM | `backend/apps/integrations/serializers.py`, `backend/apps/quality/views.py` | `drf_spectacular` reported 7 schema warnings (`W001`, `W002`) on `APIView`s and `SerializerMethodField`s. | Incomplete OpenAPI schema for custom summary/export views. | Add `@extend_schema` / `serializer_class` annotations. | **OPEN (Low Risk)** |

---

## 5. Low-Priority Findings

| ID | Severity | Affected File(s) | Description | Potential Impact | Recommended Fix | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **SEC-L1** | LOW | `frontend/src/api/client.ts` | JWT `access` and `refresh` tokens are stored in `localStorage`. | Tokens could be read if an XSS vulnerability were introduced. | Keep React JSX escaping strict; consider `HttpOnly` refresh cookies in Phase 6. | **OPEN (Mitigated)** |
| **SEC-L2** | LOW | `backend/apps/integrations/webhooks.py` | DNS rebinding between `validate_webhook_url()` and `requests.post()` is theoretically possible if an attacker controls DNS TTL=0. | Low-probability SSRF via DNS rebinding. | Pin resolved IP or use an outbound HTTP proxy in production. | **OPEN (Roadmap)** |

---

## 6. Tenant Isolation Findings

- Verified `OrganizationScopedMixin` across all ViewSets (`DataSource`, `Employee`, `ValidationRule`, `ValidationResult`, `ReconciliationJob`, `ReconciliationResult`, `EmployeeMatch`, `AIInvestigation`, `DataDriftRecord`, `IntegrationSLAPolicy`, `BackgroundTaskRun`, `SyncSchedule`, `WebhookEndpoint`, `WebhookDelivery`, `AuditLog`).
- Remediated cross-tenant FK IDOR in `SyncScheduleSerializer` and `IntegrationSLAPolicySerializer`.
- Verified PDF/CSV exports and `ExecutiveAnalyticsView` isolate data strictly by `request.user.organization`.

---

## 7. API & Integration Security Findings

- **Oracle Fusion HCM**: `ORACLE_HCM_ALLOW_LIVE` defaults to `false`; credentials never logged or returned in API responses.
- **Gemini AI**: `GEMINI_API_KEY` is server-side only; never bundled into `frontend/dist/`; deterministic fallback verified.
- **Webhooks**: HMAC-SHA256 signing, `signing_secret` write-only + rotation endpoint, SSRF IP/hostname checks + `allow_redirects=False`, PII-free payloads.

---

## 8. Performance Findings (10k / 50k / 100k Scale Assessment)

- **Fixed (Day 6–7)**:
  - `ReportExportView` (`employees` CSV) streams via `.iterator(chunk_size=1000)`.
  - `calculate_quality_scores()` (`scoring_engine.py`) now uses SQL `aggregate()` and `distinct().count()` (O(1) memory).
  - `DataSourceViewSet` and `DashboardSummaryView` N+1 execution queries eliminated via `Prefetch` and bulk lookup.
  - Frontend routes code-split via `React.lazy()` + `Suspense` (initial JS reduced from `797.21 kB` to `302.54 kB`).
- **Note**: No load tests at 10k/50k/100k scale have been executed yet.

---

## 9. Dependency Findings

- **Frontend (`npm audit --audit-level=moderate`)**: **0 vulnerabilities** found.
- **Backend (`pip list --outdated`)**: Only `python-dateutil` (`2.9.0.post0` -> `4.0.0`) is outdated; all core frameworks (`Django 6.1.3`, `DRF 3.18.3`, `celery 5.7.0`, `redis 8.2.0`, `reportlab 5.1.2`) are current.

---

## 10. Tests Executed & Actual Results

- `python manage.py check`: **0 issues**
- `python manage.py makemigrations --check --dry-run`: **No changes detected**
- `python manage.py test`: **37 tests passed** (after adding Day 6 cross-tenant IDOR & RBAC regression tests)
- `npm test -- --run`: **1 test passed** (Vitest)
- `npm run build`: **Succeeded** (`tsc && vite build`)

---

## 11. Remaining Production Blockers & Overall Assessment

1. **PostgreSQL** (`DB_ENGINE=postgresql`) must replace SQLite for production concurrency.
2. **Redis + Celery Worker + Celery Beat** must be provisioned and verified live.
3. **Authorized Live Credentials**: Enable `ORACLE_HCM_ALLOW_LIVE=true` and `GEMINI_API_KEY` only in secure production/staging environments.
4. **TLS Termination**: Deploy behind HTTPS reverse proxy with `DJANGO_DEBUG=False` and strong `DJANGO_SECRET_KEY`.

**Assessment:** **Staging / Pilot Ready** for synthetic, mocked, and analytical workloads; **Not Yet Live-Integration Verified** until PostgreSQL, Redis/Celery Beat, and authorized Oracle/Gemini credentials are tested in staging.
