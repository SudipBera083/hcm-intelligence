# HCM Intelligence

**AI-powered Enterprise HR Data Quality, Reconciliation & Integration Intelligence Platform.**

[![CI](https://github.com/SudipBera083/hcm-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/SudipBera083/hcm-intelligence/actions/workflows/ci.yml)
[![Infrastructure Integration](https://github.com/SudipBera083/hcm-intelligence/actions/workflows/infrastructure-integration.yml/badge.svg)](https://github.com/SudipBera083/hcm-intelligence/actions/workflows/infrastructure-integration.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-indigo.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12+-blue.svg)](backend/pyproject.toml)
[![Django + DRF](https://img.shields.io/badge/Django-5.1--6.0%20%2B%20DRF-092E20.svg)](backend/requirements.txt)
[![React + TypeScript](https://img.shields.io/badge/Frontend-React%20%2B%20TypeScript-61DAFB.svg)](frontend/package.json)

> **Not an HRMS or Payroll Replacement:** HCM Intelligence is an intelligence, validation, and reconciliation control plane that sits alongside enterprise HR systems of record (such as Oracle Fusion HCM and HRIS/payroll platforms) to detect discrepancies, isolate root causes, and produce audit-ready evidence.

---

## A. Product Introduction

### The Problem
Large enterprises maintain employee and assignment records across multiple disconnected HR systems—core HCM, local HRIS, payroll, benefits, and identity directories. Silent connector failures, schema drift, and unpropagated updates leave terminated employees marked `ACTIVE`, create compensation mismatches, and break downstream reporting.

### The Solution
**HCM Intelligence** provides a multi-tenant control plane that ingests normalized employee and assignment records, runs configurable data quality rules (`VAL-001` through `VAL-018`), resolves cross-system employee identities, reconciles field-level discrepancies, synthesizes evidence-backed root-cause investigations, and exports executive reports.

### Intended Users
- **HR Technology & HRIS Engineering Leaders:** Monitor cross-system pipeline reliability and synchronization health.
- **Enterprise Data Quality & Compliance Teams:** Audit employee data completeness, validity, uniqueness, and consistency.
- **Startup Founders & Technical Evaluators:** Inspect architecture, multi-tenancy, background task safety, and end-to-end demo workflows.

### Key Differentiators
- **Two-Tier Reconciliation Counting:** Separates `EmployeeMatch`-level employee outcomes (matched, mismatched, missing in A/B, duplicate) from `ReconciliationResult` field-level findings.
- **Safe-by-Default Connectors & AI:** Live Oracle Fusion HCM calls are gated behind `ORACLE_HCM_ALLOW_LIVE=false`, and `GeminiInvestigationService` falls back to a deterministic evidence analyzer (`deterministic-evidence-analyzer`) when `GEMINI_API_KEY=""`.
- **Distributed Task Reliability:** DB-enforced active task idempotency (`409 Conflict` on duplicate active syncs), transient vs. permanent error classification, and secret-redacted exception propagation.

---

## B. Product Screenshots

Captured directly from the running **Northstar Global Enterprises** demonstration via Playwright (`1440×900` viewport, [`docs/screenshots/`](docs/screenshots/)):

| Executive Dashboard (`/dashboard`) | Guided Demo Center (`/demo`) |
|---|---|
| ![Executive Dashboard](docs/screenshots/executive-dashboard.png) | ![Guided Demo Center](docs/screenshots/demo-center.png) |

| Data Validation (`/validation`) | Cross-System Reconciliation (`/reconciliation`) |
|---|---|
| ![Data Validation](docs/screenshots/validation-results.png) | ![Cross-System Reconciliation](docs/screenshots/reconciliation-results.png) |

| AI Investigation (`/investigations`) | Data Sources & Reports (Legacy Captures) |
|---|---|
| ![AI Investigation](docs/screenshots/ai-investigation.png) | ![Reports](screenshots/reports.png) |

---

## C. Feature Overview & Verification Status

| Capability | Status | Notes |
|---|---|---|
| Multi-tenant JWT Auth, Refresh Rotation & Blacklist | Implemented & Locally Tested | `/api/v1/auth/` (`SimpleJWT`, `OrganizationScopedMixin`) |
| Guided End-to-End Demo Center (`/demo`) | Implemented & Locally Tested | `GET /api/v1/demo/workflow/`, 6-stage persisted state |
| Data Quality Validation (`VAL-001` to `VAL-018`) | Implemented & Locally Tested | `POST /api/v1/validation-rules/run-scan/` |
| Identity Resolution & Cross-System Reconciliation | Implemented & Locally Tested | `POST /api/v1/reconciliation-jobs/run/` |
| 4-Pillar Quality Scoring & Executive Analytics | Implemented & Locally Tested | Completeness (25%), Validity (30%), Uniqueness (20%), Consistency (25%) |
| CSV Exports (Formula-Injection Protected) & PDF Reports | Implemented & Locally Tested | `GET /api/v1/reports/export/<type>/`, `GET /api/v1/reports/pdf/<type>/` |
| Synthetic HRIS & Mock Oracle Connectors | Mocked / Synthetic Demo | `MockHRISConnector`, `OracleFusionHCMConnector` (`mock_mode=True`) |
| AI Investigation (`deterministic-evidence-analyzer`) | Deterministic Fallback Tested | Live Gemini synthesis requires `GEMINI_API_KEY` (unverified externally) |
| PostgreSQL 16 + Redis 7 + Celery Worker/Beat | Verified in GitHub Actions CI | `.github/workflows/infrastructure-integration.yml` |
| Live Oracle Fusion HCM Sandbox / Production | Disabled (`ORACLE_HCM_ALLOW_LIVE=false`) | Requires authorized enterprise credentials; not externally verified |

---

## D. Architecture

```mermaid
flowchart LR
    UI["React + TypeScript SPA<br/>(Vite + Tailwind + Recharts)"] -->|JWT Bearer + Axios| API["Django REST API<br/>(DRF + SimpleJWT + drf-spectacular)"]
    API --> Tenant["Auth & Tenant Isolation<br/>(OrganizationScopedMixin + RBAC)"]
    Tenant --> Val["Validation Engine<br/>(VAL-001..VAL-018)"]
    Tenant --> IDRes["Identity Resolution"]
    Tenant --> Recon["Reconciliation Engine"]
    Tenant --> AI["Investigation Engine<br/>(Deterministic Fallback / Gemini)"]
    Tenant --> Rep["Reporting Layer<br/>(CSV + ReportLab PDF)"]
    Tenant --> Conn["Integration Connectors<br/>(MockHRIS / Oracle Mock)"]
    Conn -. "Disabled: ORACLE_HCM_ALLOW_LIVE=false" .-> Oracle[("Oracle Fusion HCM")]
    AI -. "Disabled when GEMINI_API_KEY=''" .-> Gemini[("Google Gemini API")]
    API --> PG[("PostgreSQL 16 / SQLite Dev")]
    API --> Redis[("Redis 7 Broker & Cache")]
    Redis --> Worker["Celery Workers"]
    Beat["Celery Beat"] --> Redis
    Worker --> Conn
    Worker --> PG
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for sequence diagrams, module boundaries, and design tradeoffs.

---

## E. Technology Stack

- **Backend (`backend/requirements.txt`, `backend/pyproject.toml`):** Python `>=3.12`, Django `>=5.1,<6.1`, Django REST Framework `>=3.15,<4.0`, `djangorestframework-simplejwt>=5.3,<6.0`, `django-cors-headers>=4.4,<5.0`, `drf-spectacular>=0.27,<1.0`, `django-filter>=24.3,<26.0`, `celery>=5.4,<6.0`, `redis>=5.0,<8.0`, `reportlab>=4.2,<5.0`, `requests>=2.32,<3.0`, Ruff `0.17.6`, Coverage `7.18.0`.
- **Frontend (`frontend/package.json`):** React, TypeScript `~6.0.3` (strict mode), Vite `^8.4.0`, Tailwind CSS `^4.3.5`, `react-router-dom ^7.18.7`, `axios ^1.21.1`, `recharts ^3.11.1`, `lucide-react ^1.81.0`, Vitest `^5.1.2`, React Testing Library `^16.3.3`, ESLint `^10.16.0`.

---

## F. Quick Start

### 1. Environment Configuration
```powershell
git clone https://github.com/SudipBera083/hcm-intelligence.git
cd hcm-intelligence
copy .env.example .env
```
Ensure `.env` keeps `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=` empty for safe local evaluation.

### 2. Backend Setup & Enterprise Demo Generation
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe manage.py migrate
$env:DEMO_ADMIN_PASSWORD = "<choose-a-strong-local-password>"
.\.venv\Scripts\python.exe manage.py generate_enterprise_demo --employees 20000 --seed 42
.\.venv\Scripts\python.exe manage.py runserver 8000
```
> **Note:** Demo accounts are created only when `DJANGO_DEBUG=True` (or `ALLOW_DEMO_ACCOUNT_INIT=true`). Passwords are read from `DEMO_ADMIN_PASSWORD` / `DEMO_USER_PASSWORD` or generated securely—never hardcoded.

### 3. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. API documentation is available at `http://localhost:8000/api/docs/` (Swagger) and `http://localhost:8000/api/redoc/`.

---

## G. Demo Instructions

1. Open `http://localhost:5173/login` and sign in with `demo_northstar_global_enterpr` and the `DEMO_ADMIN_PASSWORD` you configured (or register a new workspace).
2. Review **Dashboard** (`/dashboard`) for the **Northstar Global Enterprises** `SYNTHETIC ENTERPRISE DEMO` banner, 4-pillar quality scores, `EmployeeMatch` reconciliation summary, and recent deterministic investigations.
3. Open **Demo Center** (`/demo`) from the sidebar to follow the 6-stage guided workflow:
   - Inspect **Northstar Oracle Fusion HCM** and **Northstar Enterprise HRIS** (Stage 1).
   - Dispatch **Sync Now** (Stage 2) with confirmation dialog and 3s controlled polling.
   - Run **Validation Scan** (`VAL-001`–`VAL-018`) (Stage 3).
   - Execute **Reconciliation** and filter field-level findings by category, severity, status, or employee ID (Stage 4).
   - Launch a 1-click **AI Investigation** on a persisted mismatch and review `"Deterministic Fallback (No Live LLM)"` evidence (Stage 5).
   - Click **Generate & Download Executive PDF** (Stage 6).

Full walkthrough: [docs/DEMO_RUNBOOK.md](docs/DEMO_RUNBOOK.md).

---

## H. Testing & CI

### Local Verification Commands
```powershell
# Backend (from backend/)
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe -m coverage run manage.py test
.\.venv\Scripts\python.exe -m coverage report --fail-under=85

# Frontend (from frontend/)
npm run lint
npx tsc --noEmit
npm test -- --run
npm run build
```

### GitHub Actions Workflows
- **[CI](.github/workflows/ci.yml):** Runs Ruff lint/format checks, Django system/migration checks, backend test suite with `>=85%` coverage gate, ESLint, `tsc --noEmit`, Vitest, and Vite production build.
- **[Infrastructure Integration](.github/workflows/infrastructure-integration.yml):** Provisions live **PostgreSQL 16**, **Redis 7**, two **Celery workers**, and **Celery Beat** to verify migrations, `scripts/verify_postgres.py`, full backend tests, and multi-worker concurrency.
- **[Security Dependency Audit](.github/workflows/security.yml):** Runs `pip-audit` (`--strict`, JSON artifact) on Python production dependencies and `npm audit --audit-level=high` on frontend dependencies.
- **[Docker Build & Deployment Simulation](.github/workflows/docker-build.yml):** Builds the production `backend/Dockerfile` via Buildx (no publish), inspects non-root/Gunicorn/healthcheck/secret-exclusion properties, validates `docker-compose.yml`, and simulates a full PostgreSQL 16 + Redis 7 + Gunicorn + Celery Worker/Beat deployment.

---

## I. Security & Current Limitations

- **No Public Hosted Demo / Synthetic Data Only:** Run locally via [External Evaluator Guide](docs/EXTERNAL_EVALUATOR_GUIDE.md) using the synthetic **Northstar Global Enterprises** dataset (`@example.test`).
- **Safe-by-Default External Boundaries:** `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=""` by default; live Oracle Fusion HCM pods, live Gemini synthesis, and managed cloud deployments are not externally verified.
- **Synchronous Validation & Reconciliation APIs:** `run-scan` and `reconciliation-jobs/run` execute inside atomic HTTP transactions today; Celery offloading is planned for >100k-employee workloads.

---

## Documentation Index

### Evaluator & Technical Credibility
- [External Evaluator Guide (10-Min Walkthrough)](docs/EXTERNAL_EVALUATOR_GUIDE.md)
- [Technical Credibility Brief](docs/TECHNICAL_CREDIBILITY.md)
- [Engineering Decisions](docs/ENGINEERING_DECISIONS.md)
- [Verification Evidence](docs/VERIFICATION_EVIDENCE.md)
- [Architecture Guide](docs/ARCHITECTURE.md)
- [API Reference](docs/API_REFERENCE.md)
- [Enterprise Demo Runbook](docs/DEMO_RUNBOOK.md)
- [Deployment Readiness & Security Checklist](docs/DEPLOYMENT_READINESS.md)
- [Security Architecture](docs/SECURITY.md)
- [Roadmap & Known Limitations](docs/ROADMAP.md)

### Product, Market & Career Positioning
- [Founder Showcase (3-Min Overview)](docs/FOUNDER_SHOWCASE.md)
- [Visual Product Showcase](docs/PRODUCT_VISUAL_SHOWCASE.md)
- [Founder Introduction](docs/FOUNDER_INTRODUCTION.md)
- [Founder Brief](docs/FOUNDER_BRIEF.md)
- [Technical Portfolio Case Study](docs/TECHNICAL_PORTFOLIO_CASE_STUDY.md)
- [Product Positioning](docs/PRODUCT_POSITIONING.md)
- [Product Differentiation](docs/PRODUCT_DIFFERENTIATION.md)
- [Market Validation & Competitive Matrix](docs/DAY_13_2_37_MARKET_VALIDATION.md)
- [Product One-Pager](docs/PRODUCT_ONE_PAGER.md)
- [Founder & CTO Technical Brief](docs/FOUNDER_TECHNICAL_BRIEF.md)
- [Technical Case Study](docs/TECHNICAL_CASE_STUDY.md)
- [Product Demo Script (7-Min)](docs/PRODUCT_DEMO_SCRIPT.md)
- [Product Showcase & UI Audit](docs/PRODUCT_SHOWCASE_AUDIT.md)
- [Business Value & Illustrative ROI Model](docs/BUSINESS_VALUE_AND_ROI.md)
- [Competitive Landscape](docs/COMPETITIVE_LANDSCAPE.md)
- [Startup Opportunity Map](docs/STARTUP_OPPORTUNITY_MAP.md)
- [Product Limitations](docs/PRODUCT_LIMITATIONS.md)
- [Career Positioning](docs/CAREER_POSITIONING.md)
- [Startup Outreach Templates](docs/STARTUP_OUTREACH_TEMPLATES.md)
- [14-Day External Validation Roadmap](docs/DAY_13_2_37_EXTERNAL_VALIDATION_ROADMAP.md)
- [30-Day Commercialization Roadmap](docs/30_DAY_COMMERCIALIZATION_ROADMAP.md)
