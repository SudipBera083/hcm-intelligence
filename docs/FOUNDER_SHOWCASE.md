# HCM Intelligence — Founder & CTO Showcase

> **3-Minute Executive Summary:** **HCM Intelligence** is an independent, AI-assisted **Enterprise HR Data Quality, Reconciliation & Integration Intelligence Platform**. It sits alongside systems of record (such as Oracle Fusion HCM and HRIS/payroll platforms) as a read/reconcile control plane—catching silent cross-system drift before it corrupts payroll, compliance, or workforce reporting.

---

## 1. What HCM Intelligence Is (and Is Not)

- **What it is:** A multi-tenant control plane for ingesting normalized HR records, validating data quality (`VAL-001`–`VAL-018`), resolving cross-system employee identities, reconciling field-level discrepancies, investigating root causes with verifiable database evidence, and generating executive PDF/CSV reports.
- **What it is NOT:** An HRMS, a payroll engine, a replacement for Oracle Fusion HCM or Workday, a generic AI chatbot, or a production-proven commercial SaaS with paying customers.

---

## 2. The Enterprise HR Data Problem & Why Sync Alone Is Insufficient

Enterprises rarely run one HR database. Core HCM (Oracle Fusion HCM, Workday), regional HRIS, payroll, benefits, and identity directories drift whenever:
- Scheduled integrations fail silently or partially load batches.
- Effective-dated assignments update in core HCM but fail to propagate to payroll.
- Terminated workers remain `ACTIVE` in downstream systems, or compensation/department updates diverge.

**Why synchronization alone is insufficient:** iPaaS tools and API connectors verify that an HTTP payload or file *transferred*—not that the resulting workforce state across Source A and Source B is complete, valid, unique, and consistent at the employee and field level.

---

## 3. Approach & Core Capabilities

| Capability | Status | How It Works in the Codebase |
|---|---|---|
| **HR Data Normalization** | **Implemented** | Normalizes heterogeneous employee/assignment payloads into `Employee` and effective-dated `Assignment` models (`apps/employees/`). |
| **Employee Identity Matching** | **Implemented** | `identity_resolution.py` maps records across sources into mutually exclusive `EmployeeMatch` buckets (`MATCHED`, `MISMATCHED`, `MISSING_IN_SOURCE_A/B`, `DUPLICATE_RECORD`). |
| **Effective-Dated Validation** | **Implemented** | `VAL-001` through `VAL-018` (`validation_rules.py`) check completeness, format, uniqueness, and effective-date/status business rules. |
| **Cross-System Reconciliation** | **Implemented** | `reconciliation_engine.py` pairs `EmployeeMatch` counts with granular `ReconciliationResult` field discrepancies (`OPEN` / `INVESTIGATING` / `RESOLVED`). |
| **Data Drift & 4-Pillar Scoring** | **Implemented** | `scoring_engine.py` & `analytics_engine.py` compute weighted scores (Completeness 25%, Validity 30%, Uniqueness 20%, Consistency 25%) and `DataQualitySnapshot` trends. |
| **Evidence-Based AI Investigations** | **Implemented (Deterministic Fallback)** | `ai_service.py` gathers confirmed DB facts first, calls Gemini only when `GEMINI_API_KEY` is set, and falls back to `deterministic-evidence-analyzer` when unset. |
| **Monitoring & Reporting** | **Implemented** | `/monitoring` execution/task telemetry, ReportLab `executive-quality` PDFs, and formula-injection-protected CSV exports (`export_service.py`). |
| **Live Oracle / Gemini Connectors** | **Partially Implemented (Gated)** | Connector & client code exists with mocked/error-handling tests, gated behind `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=""`. |
| **Async >100k Validation/Reconcile & SSO** | **Planned** | Offloading `run-scan` and `reconciliation-jobs/run` to Celery, streaming CSVs, and enterprise SSO/SAML are planned. |

---

## 4. Architecture & Technology Stack

- **Backend:** Python 3.12+, Django, Django REST Framework, `SimpleJWT` (rotation + blacklisting), `drf-spectacular` (OpenAPI 3), PostgreSQL 16 (SQLite in local dev), Redis 7, Celery Workers & Beat, ReportLab.
- **Frontend:** React, TypeScript (strict mode), Vite, Tailwind CSS, Recharts, React Router, Axios.
- **Infrastructure & CI:** Multi-stage non-root Gunicorn `Dockerfile`, `docker-compose.yml` (with dedicated `migrate` service), and 4 GitHub Actions workflows (`CI`, `Infrastructure Integration`, `Security Dependency Audit`, `Docker Build & Deployment Simulation`).

---

## 5. Northstar Global Enterprises Synthetic Demonstration

Evaluators can run the local **Northstar Global Enterprises** environment (`20,000` synthetic employees across mocked Oracle Fusion HCM and Enterprise HRIS sources, `@example.test` emails) and walk through the 6-stage **Demo Center** (`/demo`) in ~10 minutes (`docs/EXTERNAL_EVALUATOR_GUIDE.md`).

---

## 6. Genuine Engineering Evidence & Security Controls

- **Local Verification (on `52ce02d` / `2138d1d`):** `153` backend tests (`1` skipped, `95%` coverage on `52ce02d`), `82` Vitest frontend tests (`20` files), `9/9` Playwright browser E2E tests (`5,000` logical employees), `ruff`, `eslint`, `tsc --noEmit`, and `vite build`.
- **CI Verification (GitHub Actions on `2138d1d`):** `CI`, `Security Dependency Audit` (`pip-audit` + `npm audit`), `Docker Build & Deployment Simulation`, and `Infrastructure Integration` (PostgreSQL 16 + Redis 7 + 2 Celery workers + Celery Beat) all completed with `success`.
- **Security Controls:** `OrganizationScopedMixin` tenant isolation, RBAC (`ADMIN`/`ANALYST`/`VIEWER`), `validate_production_settings()` fail-fast checks, DB-enforced Celery task idempotency (`409 Conflict` on duplicate active syncs), secret-redacted task errors, SSRF-blocked HMAC webhooks, and CSV formula-injection neutralization.

---

## 7. Current Limitations, Commercial Applications & Collaboration

- **Limitations:** Synthetic data only; no public hosted demo; live Oracle Fusion HCM (`ORACLE_HCM_ALLOW_LIVE=false`) and live Gemini (`GEMINI_API_KEY=""`) not externally benchmarked; zero paying customers or production deployments.
- **Commercial Applications (Hypotheses):** Pre-go-live cutover & co-existence reconciliation for Oracle Fusion HCM consultancies; downstream data-quality auditing for Unified HR APIs (`Finch`, `Merge`) and People Ops platforms (`Aragorn AI`).
- **Collaboration Opportunities:** Technical architecture feedback, synthetic-data adapter spikes, Oracle HCM consulting pilot discussions, or Founding/Backend/Integration Engineer roles.
