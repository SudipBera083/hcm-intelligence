# HCM Intelligence — Founder & CTO Technical Brief

## What You Are Evaluating
HCM Intelligence is an independently built full-stack enterprise HR data quality and cross-system reconciliation platform. It demonstrates end-to-end ownership across **Django/DRF**, **PostgreSQL**, **Redis/Celery**, **React/TypeScript**, **Docker**, **GitHub Actions CI**, and **Playwright E2E**.

## 5 Architectural Highlights Worth Inspecting
1. **Two-Tier Reconciliation (`apps/quality/services/`):** `EmployeeMatch` enforces mutually exclusive employee counts while `ReconciliationResult` tracks granular field discrepancies—preventing the double-counting bugs common in naive HR diff tools.
2. **Idempotent Distributed Tasks (`apps/integrations/services/`):** `dispatch_background_task()` pairs `select_for_update()` with a partial unique DB constraint on `ACTIVE_TASK_STATUSES`, returning `409 Conflict` on duplicate active syncs and redacting all URL/header/token secrets from `SanitizedTaskError`.
3. **Deterministic AI Fallback (`apps/quality/ai_service.py`):** `gather_investigation_evidence()` builds structured DB evidence first, then calls Gemini only if `GEMINI_API_KEY` is configured; otherwise it produces structured deterministic analysis without hallucinating live LLM claims.
4. **Hardened Auth & Exports:** SimpleJWT (30m access, 7d rotating/blacklisted refresh), `OrganizationScopedMixin` tenant isolation, SSRF-checked HMAC webhooks, and CSV formula-injection neutralization.
5. **Production Container & Health Probes (`backend/Dockerfile`, `config/health.py`):** Multi-stage non-root Gunicorn image with separate `/api/health/live/` and `/api/health/ready/` (DB + Redis) probes and a dedicated Compose `migrate` service.

## Honest State of Verification
- Verified locally on SQLite + Playwright Chromium (`5,000` logical employees) and in GitHub Actions CI for PostgreSQL 16 + Redis 7 + 2 Celery Workers + Beat.
- `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=""` by design; no live customer data or paid cloud deployment is claimed.
