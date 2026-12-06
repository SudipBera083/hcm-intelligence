# HCM Intelligence — Founder Brief

## 1. Problem
Enterprises run workforce data across disconnected systems—core HCM (Oracle Fusion HCM, Workday), regional HRIS, payroll, and identity directories. Silent connector failures, schema drift, and unpropagated updates cause terminated employees to remain `ACTIVE`, salary mismatches, and manual spreadsheet reconciliation before every payroll or audit cycle.

## 2. Solution
**HCM Intelligence** is an AI-powered Enterprise HR Data Quality, Reconciliation & Integration Intelligence Platform. It operates as an independent control plane alongside systems of record (not an HRMS replacement) to:
- Ingest normalized `Employee` and effective-dated `Assignment` records.
- Run `18` configurable validation rules (`VAL-001`–`VAL-018`) and compute a weighted 4-pillar quality score.
- Perform two-tier cross-system reconciliation (`EmployeeMatch` employee parity vs. `ReconciliationResult` field discrepancies).
- Generate evidence-backed root-cause investigations (with deterministic fallback) and audit-ready PDF/CSV reports.

## 3. Target Market
- **Initial ICP:** Oracle Fusion HCM implementation consultancies and HRIS integration teams managing cutovers and co-existence landscapes.
- **Strategic Ecosystem Prospects:** HR-tech startups, unified HR APIs (Finch, Merge), and People Ops platforms (e.g., Aragorn AI) needing downstream data-quality and reconciliation intelligence.

## 4. Architecture & Current Implementation
- **Backend:** Python 3.12, Django, DRF, `SimpleJWT` (rotation + blacklisting), `OrganizationScopedMixin` multi-tenancy, PostgreSQL 16 (SQLite dev), Redis 7, Celery Worker & Beat.
- **Frontend:** React, TypeScript (strict mode), Vite, Tailwind CSS, Recharts, with Executive Dashboard (`/dashboard`) and Guided Demo Center (`/demo`).
- **Safety & Testing:** `ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""` (deterministic fallback), `153` backend tests (`95%` coverage), `82` frontend tests, `9/9` Playwright E2E, and 4 GitHub Actions CI/Security/Docker/Infrastructure workflows.

## 5. Demonstration Workflow
Evaluators can run the local **Northstar Global Enterprises** (`20,000` synthetic employees) walkthrough in ~10 minutes via `docs/EXTERNAL_EVALUATOR_GUIDE.md` (`/demo` 6-stage workflow from data-source inspection through Executive PDF export).

## 6. Limitations & Future Direction
- **Current Limitations:** Synthetic data only; live Oracle Fusion HCM (`ORACLE_HCM_ALLOW_LIVE=false`) and live Gemini synthesis (`GEMINI_API_KEY=""`) are disabled/unverified externally; synchronous `run-scan` and `reconciliation-jobs/run` endpoints; no paid cloud hosting or paying customers yet.
- **Future Direction:** Live Oracle Fusion HCM sandbox validation, Workday/Finch/Merge connector adapters, Celery-offloaded >100k-row validation/reconciliation, and SSO/SAML for pilot customers.
