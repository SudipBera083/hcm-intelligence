# Career Positioning Strategy

**Profile:** Oracle Fusion HCM Technical Professional (Oracle Fusion HCM, SQL/PL/SQL, BI Publisher, OTBI, HCM Extracts, Oracle REST APIs, OIC exposure) who independently architected and built **HCM Intelligence** (Python/Django/DRF, Celery/Redis, PostgreSQL, React/TypeScript, Docker, Playwright E2E).

> **Strict Attribution Rule:** HCM Intelligence is an independent personal engineering project using synthetic Northstar data only—never represented as Cognizant work or built with confidential employer/client data.

---

## 1. Role Fit Assessment (6 Target Roles)

| Target Role | Fit Today | Why It Fits | Preparation Needed |
|---|---|---|---|
| **1. Integration Engineer** | **Strongest Match** | Combines enterprise Oracle Fusion HCM integration experience (REST APIs, effective dating, HCM Extracts, OIC) with Python/Django, Celery/Redis idempotency, SSRF-safe HMAC webhooks, and error classification. | Practice live non-Oracle vendor OAuth2/rate-limit edge cases (e.g., Workday/Finch/Merge). |
| **2. Backend Engineer** | **Strongest Match** | End-to-end Django/DRF service architecture, multi-tenant isolation, PostgreSQL row locking & partial unique constraints, CSV/PDF security, and `95%` test coverage (`153` tests). | Deepen PostgreSQL `EXPLAIN ANALYZE` query tuning at >100k-row scale and async job offloading. |
| **3. Founding Engineer** | **Strong Match** | Demonstrates 0-to-1 full-stack ownership across backend, React/TypeScript, Docker, 4 GitHub Actions CI workflows, Playwright E2E, and product/market documentation. | Gain live cloud deployment & production observability experience (AWS/GCP/Render, APM, TLS ops). |
| **4. Oracle HCM Technical Consultant** | **Strongest Domain Match** | Directly bridges Oracle Fusion HCM data structures (Worker/Assignment/effective dating, OTBI/BIP/HDL) with modern Python automation and reconciliation tooling. | Highlight live project delivery separately from this independent synthetic-data platform. |
| **5. AI Engineer — Enterprise Applications** | **Good Match (Requires Prep)** | Demonstrates grounded evidence-first architecture (`gather_investigation_evidence`), JSON schema validation, and deterministic fallback (`deterministic-evidence-analyzer`). | Build LLM evaluation harnesses, prompt/latency benchmarks with live APIs, and RAG/retrieval pipelines if targeting dedicated AI-engineer roles. |
| **6. Growth Engineer** | **Moderate Match (Requires Prep)** | Shows product-onboarding instincts (`/demo` guided 6-stage flow, ROI framing, evaluator guide), which helps in PLG startups. | Add product analytics instrumentation, A/B experimentation, and conversion funnel experience. |

---

## 2. How to Present HCM Intelligence

- **Ownership Framing:** *"I built HCM Intelligence independently to solve a recurring enterprise HR problem I knew from Oracle Fusion HCM—silent cross-system drift between core HCM and downstream HRIS/payroll."*
- **On Synthetic Data (`ORACLE_HCM_ALLOW_LIVE=false`):** *"Because HR data is sensitive PII, I intentionally gated live Oracle access and built a deterministic 20k-employee synthetic dataset so any evaluator can audit the full pipeline safely."*
- **On Deterministic AI (`GEMINI_API_KEY=""`):** *"In HR auditing, ungrounded LLM guesses are risky. The investigation service gathers confirmed DB facts first, calls Gemini only when configured, and falls back deterministically."*
