# Startup Outreach Templates

> **Guidelines:** All templates are honest, concise, technically grounded, and claim **zero** paying customers, revenue, or production traction. Customize `[Bracketed]` fields with real observations about the recipient's product before sending.

---

## 1. Short LinkedIn Connection Request (<= 300 chars)
> Hi `[Name]`, I've been following `[Company]`'s work on `[specific product area, e.g., HRIS/payroll integrations]`. Coming from an Oracle Fusion HCM background, I recently built an open-source/independent HR data reconciliation & validation platform (Django/React/Celery). Would love to connect!

## 2. LinkedIn Message to a Technical Founder
> Hi `[Name]` — thanks for connecting. I noticed `[Company]` handles `[e.g., unifying HRIS and vendor feeds / payroll syncs]`. Having worked extensively with Oracle Fusion HCM data models, I built **HCM Intelligence** independently to test a control-plane approach for catching silent cross-system salary, status, and assignment drift (`18` validation rules, two-tier `EmployeeMatch` reconciliation, Celery idempotency, and a Playwright-verified `/demo` workflow on synthetic data).
>
> No sales pitch—I'd genuinely value your technical perspective on whether cross-system reconciliation is a pain point your customers hit post-sync. Happy to share the repo or a 5-minute walkthrough if helpful.

## 3. Email to a Startup CTO
**Subject:** Technical note on HR data reconciliation + Oracle HCM edge cases (`[Company]`)
> Hi `[Name]`,
>
> I've been studying `[Company]`'s architecture around `[Integration Studio / Unified API / Payroll infrastructure]`.
>
> From my background in Oracle Fusion HCM integrations and Python/Django, one gap I kept seeing was *post-sync verification*—confirming that effective-dated assignments, compensation updates, and terminations actually agree across HR systems without manual CSV diffing.
>
> To explore this, I independently built **HCM Intelligence** (Django/DRF, Celery/Redis, PostgreSQL, React/TypeScript, `95%` backend coverage, 9/9 Playwright E2E) using a deterministic 20k-employee synthetic dataset (`Northstar Global Enterprises`).
>
> If you're open to it, I'd love 10 minutes to show you the `/demo` workflow and hear how `[Company]` approaches data-quality validation and reconciliation today.
>
> Best,  
> `[Your Name]` | `[GitHub Repo Link]`

## 4. Product Collaboration Proposal
> **Context:** `[Company]` excels at `[moving/unifying HRIS data / workforce analytics]`, while teams still struggle to audit whether Source A (e.g., Oracle Fusion HCM) and Source B (payroll/HRIS) agree on salary, status, and assignment dates.
>
> **Proposal:** A lightweight technical spike connecting `[Company]`'s webhook/API output as a `DataSource` adapter in HCM Intelligence to run `VAL-001`–`VAL-018` quality scoring and two-tier reconciliation on synthetic test data—evaluating whether a dedicated quality/reconciliation layer adds value for your customers.

## 5. Technical Evaluation Invitation
> Hi `[Name]`, here is the evaluation package for **HCM Intelligence** (`[GitHub Repo Link]`):
> - **Architecture & API:** `docs/ARCHITECTURE.md`, `docs/API_REFERENCE.md`
> - **7-Min Demo Script:** `docs/PRODUCT_DEMO_SCRIPT.md` (uses the synthetic `Northstar Global Enterprises` environment at `/demo` with `ORACLE_HCM_ALLOW_LIVE=false`)
> - **Technical Case Study:** `docs/TECHNICAL_CASE_STUDY.md`
>
> Feedback on the reconciliation data model or Celery idempotency design is very welcome.

## 6. Follow-Up Message (5–7 Days Later)
> Hi `[Name]`, bumping this once in case it was buried. If `[Company]` isn't focused on cross-system HR data reconciliation right now, totally understood—just wanted to share the 1-pager (`docs/PRODUCT_ONE_PAGER.md`) in case it's useful to your engineering team.

## 7. Job Opportunity Introduction
> Hi `[Name]`, I saw `[Company]` is hiring for `[Role Title]`. Alongside my professional background in Oracle Fusion HCM integrations (REST APIs, HCM Extracts, SQL/PL/SQL, OIC), I independently built **HCM Intelligence**—a multi-tenant Django/DRF, Celery/Redis, React/TypeScript platform for HR data validation and reconciliation (`152` backend tests at `95%` coverage, `82` frontend tests, `9/9` Playwright E2E).
>
> I'd love to be considered for `[Role Title]` and walk through the codebase (`docs/FOUNDER_TECHNICAL_BRIEF.md`).
