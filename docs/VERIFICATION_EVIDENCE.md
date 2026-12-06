# HCM Intelligence — Verification Evidence

This document distinguishes **local verification** executed directly in the workspace from **historical GitHub Actions CI evidence** recorded on commit `52ce02de21c4fb34792a63399f98b00f18b79120`.

---

## 1. Historical GitHub Actions Evidence (Commit `52ce02de21c4fb34792a63399f98b00f18b79120`)

> **Important:** Treat these workflow outcomes as historical CI records from commit `52ce02d` unless re-verified live on GitHub Actions.

| Workflow | Jobs / Scope Verified | Status | Conclusion | Run URL |
|---|---|---|---|---|
| **CI** | `Backend (Ruff, Django Checks & Tests)` + `Frontend (ESLint, TypeScript, Tests & Vite Build)` | `completed` | `success` | https://github.com/SudipBera083/hcm-intelligence/actions/runs/47645446038 |
| **Security Dependency Audit** | `Frontend Dependencies (npm audit)` + `Python Production Dependencies (pip-audit)` | `completed` | `success` | https://github.com/SudipBera083/hcm-intelligence/actions/runs/47645445979 |
| **Docker Build & Deployment Simulation** | Buildx image build, non-root/Gunicorn inspection, Compose config, container stack simulation | `completed` | `success` | https://github.com/SudipBera083/hcm-intelligence/actions/runs/47645445958 |
| **Infrastructure Integration** | Step 6 (`verify_postgres.py` + migrations), Step 7 (`python manage.py test` on PostgreSQL 16 + Redis 7), Step 8 (2 Celery workers + Celery Beat dispatch + concurrency) | `completed` | `success` | https://github.com/SudipBera083/hcm-intelligence/actions/runs/47645445994 |

---

## 2. Local Verification Evidence (SQLite + Node.js)

Observed locally on commit `52ce02de21c4fb34792a63399f98b00f18b79120`:
- **Targeted CSV Export Security Tests:** `python manage.py test apps.quality.tests_export_security` -> `Ran 3 tests in 0.797s, OK`
- **Full Backend Test Suite & Coverage:** `python -m coverage run manage.py test` -> `Ran 153 tests in 37.504s, OK (skipped=1)`; `coverage report --fail-under=85` -> `95%` (`3825` stmts, `208` miss)
- **Backend Static & Schema Checks:** `ruff check .` (`All checks passed!`), `ruff format --check .` (`101 files already formatted`), `python manage.py check` (`0 silenced`), `python manage.py makemigrations --check --dry-run` (`No changes detected`)
- **Frontend Checks (prior Day 13.2.35/publication run, to be re-run in Phase 10):** ESLint (`0` errors), `tsc --noEmit` (`0` errors), Vitest (`20` files, `82` tests passed), Vite production build (`2850` modules), Playwright E2E (`9/9` passed in Day 13.2.31).

---

## 3. Unverified / Out-of-Scope Areas

- **Local Docker Desktop / Local PostgreSQL:** Docker Desktop daemon is offline on the local workstation; PostgreSQL 16 + Redis 7 verification relies on GitHub Actions `Infrastructure Integration`.
- **Live External Services:** `ORACLE_HCM_ALLOW_LIVE=false` and `GEMINI_API_KEY=""`; live Oracle Fusion HCM pods, live Gemini synthesis, and managed cloud deployments are not externally verified.
