# Career Positioning Strategy

**Profile:** Oracle Fusion HCM Technical Professional (Oracle Fusion HCM, SQL/PL/SQL, BI Publisher, OTBI, HCM Extracts, Oracle REST APIs, OIC exposure) who independently architected and built **HCM Intelligence** (Python/Django/DRF, Celery/Redis, PostgreSQL, React/TypeScript, Docker, Playwright E2E).

> **Strict Attribution Rule:** HCM Intelligence is an independent personal engineering project using synthetic Northstar data only—never represented as Cognizant work or built with confidential employer/client data.

---

## 1. Role Fit Assessment

| Target Role | Fit Level | Why It Fits | Gaps to Address |
|---|---|---|---|
| **Integration Engineer (HR Tech / Unified API)** | **Strongest Match** | Combines real enterprise Oracle Fusion HCM domain knowledge (effective dating, assignments, REST pagination) with Python/Django/Celery/webhook engineering. | Practice live multi-vendor OAuth2/rate-limit edge cases outside Oracle. |
| **HR Tech Backend / Product Engineer** | **Strongest Match** | Built end-to-end data modeling, 18-rule validation, two-tier reconciliation, multi-tenancy, and 95% test coverage. | Deepen PostgreSQL query-plan tuning (`EXPLAIN ANALYZE`) at >100k rows. |
| **Founding Engineer (Early-Stage HR/Data Startup)** | **Strong Match** | Demonstrated 0-to-1 full-stack ownership (Django + React/TS + Docker + CI + E2E + docs). | Gain live cloud deployment/SRE experience (AWS/GCP/Render + APM). |
| **AI Product Engineer** | **Good Match** | Built structured evidence gathering + schema-validated Gemini client + deterministic fallback. | Add eval harnesses & prompt/token cost benchmarking if targeting pure AI roles. |
| **Growth Engineer** | **Moderate Match** | Strong technical product sense (`/demo` onboarding, ROI model), less focused on A/B growth funnels. | — |

---

## 2. How to Present HCM Intelligence & Answer Tough Questions

- **Ownership Framing:** *"I built HCM Intelligence independently from scratch to solve a recurring enterprise HR problem I understood deeply from working with Oracle Fusion HCM data structures—silent cross-system drift between core HCM and downstream HRIS/payroll."*
- **On Synthetic Data & Disabled Live Oracle (`ORACLE_HCM_ALLOW_LIVE=false`):** *"Enterprise HR systems contain sensitive PII. I intentionally gated live Oracle auth and built a deterministic 20k-employee synthetic generator + mock Oracle REST pagination so anyone can safely audit and reproduce the full pipeline without credentials or PII risk."*
- **On Deterministic AI Fallback (`GEMINI_API_KEY=""`):** *"In HR data auditing, ungrounded LLM guesses are dangerous. The service gathers verifiable database evidence first, calls Gemini only when configured, and falls back deterministically—always labeling the execution mode transparently."*
- **On Architectural Tradeoffs:** Be ready to explain why `EmployeeMatch` and `ReconciliationResult` are separated, why `dispatch_background_task` uses `select_for_update()` + partial unique constraints, and why `run-scan` is synchronous today vs. Celery-queued at >100k scale.
