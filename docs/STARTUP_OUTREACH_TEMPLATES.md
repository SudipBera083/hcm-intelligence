# Startup Outreach Templates

> **Guidelines:** All templates are honest, concise, include `https://github.com/SudipBera083/hcm-intelligence`, and claim **zero** commercial traction, paying customers, or production deployments. Customize `[Bracketed]` fields before sending manually. Do **not** automate bulk outreach.

---

## 1. Aragorn AI
**Subject:** Technical feedback / HR data reconciliation + Integration Studio (`aragorn.ai`)
> Hi `[Name]`,
>
> I've been following **Aragorn AI**'s work unifying People Ops data across Integration Studio, Analytics Studio, and Agentic Studio.
>
> Coming from an Oracle Fusion HCM background, I independently built **HCM Intelligence** (`https://github.com/SudipBera083/hcm-intelligence`)—a Django/DRF, PostgreSQL, Celery/Redis, and React/TypeScript control plane focused on *post-sync HR data quality and cross-system reconciliation* (`18` validation rules, two-tier `EmployeeMatch` vs. field-level `ReconciliationResult`, and evidence-first deterministic investigation).
>
> No sales pitch—I'd genuinely value your technical perspective on whether cross-system employee/compensation drift shows up for teams using Integration Studio, and how you think about reconciliation alongside feed replay.

---

## 2. HR-Tech Startups
**Subject:** Post-sync HR data quality & reconciliation — quick technical perspective?
> Hi `[Name]`,
>
> I noticed `[Company]` works closely with multi-vendor HRIS and workforce data feeds. From working with Oracle Fusion HCM data models, I kept seeing silent drift between core HCM and downstream HRIS/payroll (status mismatches, compensation deltas, effective-dating gaps).
>
> To explore a dedicated control plane for this, I independently built **HCM Intelligence** (`https://github.com/SudipBera083/hcm-intelligence`) on Django/DRF, Celery/Redis, PostgreSQL, and React/TypeScript (`153` backend tests at `95%` coverage, `9/9` Playwright E2E on a 20k-employee synthetic dataset).
>
> Would you be open to sharing 10 minutes of candid feedback on whether cross-system reconciliation is a pain point your team or customers run into?

---

## 3. Oracle HCM Consulting Companies
**Subject:** Cutover & co-existence reconciliation accelerator for Oracle Fusion HCM
> Hi `[Name]`,
>
> Having worked with Oracle Fusion HCM REST APIs, HCM Extracts, OTBI, and effective-dated assignment structures, I know how much manual spreadsheet effort goes into reconciling legacy HRIS/payroll feeds during Fusion HCM cutovers and co-existence projects.
>
> I independently built **HCM Intelligence** (`https://github.com/SudipBera083/hcm-intelligence`) using synthetic data (`ORACLE_HCM_ALLOW_LIVE=false`) to automate `18` HR validation rules (`VAL-001`–`VAL-018`), two-tier `EmployeeMatch` reconciliation, and ReportLab executive PDF discrepancy reports.
>
> I'd appreciate 10 minutes of feedback from your Oracle HCM delivery team on whether this kind of pre-go-live reconciliation workflow would be useful alongside HDL/OTBI checks.

---

## 4. Enterprise Integration Startups (Unified APIs / iPaaS)
**Subject:** Downstream HR reconciliation layer on top of unified HRIS APIs (`[Company]`)
> Hi `[Name]`,
>
> I've been studying `[Company]`'s approach to normalizing and syncing HRIS/payroll integrations. One problem teams still face *after* data moves is verifying that Source A (core HCM) and Source B (payroll/benefits) actually agree on salary, status, and assignment dates.
>
> I independently built **HCM Intelligence** (`https://github.com/SudipBera083/hcm-intelligence`)—a multi-tenant Django/DRF + Celery/Redis + React/TypeScript platform with DB-enforced task idempotency (`409` on duplicate active syncs), SSRF-checked HMAC webhooks, and two-tier reconciliation.
>
> Would love your engineering feedback on whether a quality/reconciliation layer downstream of unified HRIS feeds is useful or redundant in your ecosystem.

---

## 5. AI Infrastructure Startups
**Subject:** Evidence-first AI + deterministic fallback for enterprise HR auditing
> Hi `[Name]`,
>
> In enterprise HR data auditing, ungrounded LLM answers over payroll or status mismatches are risky, and live LLM keys aren't always available in secure evaluation environments.
>
> In **HCM Intelligence** (`https://github.com/SudipBera083/hcm-intelligence`), I built an evidence-first investigation pipeline (`gather_investigation_evidence()`) that separates confirmed PostgreSQL facts from hypotheses, validates structured JSON output from Gemini when configured, and falls back to a deterministic analyzer when `GEMINI_API_KEY=""`.
>
> I'd value your feedback on the architecture (`docs/TECHNICAL_CREDIBILITY.md`) and how your team approaches deterministic fallbacks for structured enterprise workflows.

---

## 6. Founders Hiring Founding Engineers
**Subject:** Founding Engineer — 0-to-1 full-stack HR data platform (`HCM Intelligence`)
> Hi `[Name]`,
>
> I'm following `[Company]`'s work on `[Product Area]`. Alongside my background in Oracle Fusion HCM integrations and SQL/PL/SQL, I independently architected and shipped **HCM Intelligence** (`https://github.com/SudipBera083/hcm-intelligence`) end-to-end:
> - **Backend:** Django/DRF, multi-tenant RBAC, PostgreSQL 16, Celery/Redis idempotent tasks, `153` tests (`95%` coverage).
> - **Frontend & CI:** React/TypeScript (strict), `82` Vitest tests, `9/9` Playwright E2E, Docker Compose, and 4 GitHub Actions workflows (including `pip-audit`, `npm audit`, and live PG/Redis/Celery CI).
>
> If you're looking for a Founding Engineer who can own architecture, security, and product delivery 0-to-1, I'd love to share the 10-minute evaluator walkthrough (`docs/EXTERNAL_EVALUATOR_GUIDE.md`) and chat.

---

## 7. Technical Hiring Managers
**Subject:** Application / Technical Walkthrough — `[Role Title]` (`[Company]`)
> Hi `[Name]`,
>
> I'm applying for `[Role Title]` at `[Company]`. My background combines enterprise Oracle Fusion HCM integrations (REST APIs, HCM Extracts, SQL/PL/SQL, OIC) with independent full-stack systems engineering.
>
> My flagship independent project, **HCM Intelligence** (`https://github.com/SudipBera083/hcm-intelligence`), demonstrates production-minded Django/DRF, PostgreSQL, Celery/Redis, React/TypeScript, and security engineering (`153` backend tests at `95%` coverage, `82` frontend tests, `9/9` Playwright E2E, and passing PostgreSQL 16 + Redis 7 + Celery CI).
>
> I'd welcome the chance to walk through the codebase (`docs/TECHNICAL_PORTFOLIO_CASE_STUDY.md`) with your team.
