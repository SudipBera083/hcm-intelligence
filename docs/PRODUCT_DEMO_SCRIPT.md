# HCM Intelligence — 7-Minute Product Demonstration Script

**Environment:** Northstar Global Enterprises synthetic dataset (`ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""`)  
**Target Audience:** Startup founders, HR technology leaders, engineering managers, and early evaluation partners.

---

## Scene 1 — The Business Problem (~1:00)
- **Screen:** `/dashboard` (`docs/screenshots/executive-dashboard.png`)
- **Navigation:** Sign in as `demo_northstar_global_enterpr` -> lands on `/dashboard`.
- **Talking Points:** Introduce **Northstar Global Enterprises** (`SYNTHETIC ENTERPRISE DEMO` badge). Explain that enterprises run multiple HR systems (e.g., core Oracle Fusion HCM + regional HRIS/payroll). When feeds drift, terminated employees stay `ACTIVE`, salaries diverge, and reporting breaks.
- **Expected Output:** Executive KPIs, 4-pillar quality score, and `EmployeeMatch` reconciliation summary load in 1 API request.

## Scene 2 — Data Ingestion & Sync Reliability (~1:00)
- **Screen:** `/demo` (Stages 1 & 2) (`docs/screenshots/demo-center.png`)
- **Navigation:** Click **Demo Center** in sidebar.
- **Talking Points:** Point out **Northstar Oracle Fusion HCM (Synthetic)** (`Synthetic / Mock Mode`) and **Northstar Global HRIS (Synthetic)**. Click **Sync Now** -> highlight confirmation dialog -> show idempotent `BackgroundTaskRun` + non-destructive re-sync (`records_unchanged` preserved).
- **Technical Note:** Explicitly disclose that live Oracle authentication is disabled (`ORACLE_HCM_ALLOW_LIVE=false`).

## Scene 3 — Data Quality Intelligence (~1:00)
- **Screen:** `/demo` (Stage 3) -> `/validation` (`docs/screenshots/validation-results.png`)
- **Navigation:** Trigger **Run Validation Scan** or click **View All Failures**.
- **Talking Points:** Show `VAL-001`–`VAL-018` catching duplicate identities, invalid emails, negative/missing salaries, invalid employment statuses, and multi-assignment inconsistencies, grouped by severity (`CRITICAL`, `HIGH`, `MEDIUM`).

## Scene 4 — Cross-System Reconciliation (~1:30)
- **Screen:** `/demo` (Stage 4) -> `/reconciliation` (`docs/screenshots/reconciliation-results.png`)
- **Navigation:** Execute reconciliation or filter Stage 4 table by `Salary Mismatch` and `Missing in Source B`.
- **Talking Points:** Explain **two-tier counting**: `EmployeeMatch` tracks mutually exclusive employee outcomes (`Compared = Matched + Mismatched + Missing A + Missing B + Duplicates`), whereas `ReconciliationResult` tracks granular field-level findings.

## Scene 5 — Evidence-Backed AI Investigation (~1:00)
- **Screen:** `/demo` (Stage 5) -> `/investigations` (`docs/screenshots/ai-investigation.png`)
- **Navigation:** Click **Investigate ...** on a persisted mismatch, then open `/investigations`.
- **Talking Points:** Show `gather_investigation_evidence()` pulling persisted `Employee`, `ValidationResult`, and `ReconciliationResult` facts. Explicitly point out the **`Deterministic Fallback (No Live LLM)`** badge (`deterministic-evidence-analyzer` when `GEMINI_API_KEY=""`)—never present fallback output as a live LLM call.

## Scene 6 — Executive Reporting (~0:45)
- **Screen:** `/demo` (Stage 6)
- **Navigation:** Click **Generate & Download Executive PDF**.
- **Talking Points:** Open `executive-quality_report.pdf` showing organization overview, 4 quality dimensions, critical validation findings, reconciliation summary, investigation summaries, and the **Synthetic Data Disclaimer**.

## Scene 7 — Business Value & Q&A (~0:45)
- **Talking Points:** Summarize how centralizing ingestion monitoring, 18-rule validation, cross-system reconciliation, and evidence-backed triage can reduce manual HR ops reconciliation hours (referencing illustrative model in `docs/BUSINESS_VALUE_AND_ROI.md`, without claiming measured customer savings).

---

## Known Demo Limitations
- Runs on synthetic Northstar data in `Synthetic / Mock Mode`; live Oracle REST and live Gemini synthesis are intentionally disabled.
- Local evaluation defaults to SQLite with eager Celery execution unless PostgreSQL + Redis + Celery workers are started via Docker Compose.
