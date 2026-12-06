# HCM Intelligence — Product Positioning

**Positioning Statement:**  
**HCM Intelligence** is an AI-powered Enterprise HR Data Quality, Reconciliation & Integration Intelligence Platform. It operates as an independent control plane alongside enterprise HR systems of record—not as an HRMS or payroll replacement.

---

## 1. Vision & Mission

- **Vision:** Eliminate silent HR data drift and manual cross-system reconciliation across enterprise workforce ecosystems.
- **Mission:** Give HR technology, people operations, and integration engineering teams continuous visibility into employee data completeness, validity, uniqueness, and cross-system consistency—backed by deterministic rules, verifiable evidence, and audit-ready reporting.

---

## 2. Problem Statement & Cost

Large enterprises rarely run a single HR database. Core HCM (e.g., Oracle Fusion HCM, Workday), regional HRIS, payroll, benefits, and identity directories drift whenever integrations partially fail, transformations drop fields, or offboarding updates lag.
- **Why existing HRMS & iPaaS tools fall short:** HRMS platforms validate only their own local schema; iPaaS tools (Workato, MuleSoft) orchestrate API calls/workflows but do not provide continuous cross-system employee identity matching, two-tier discrepancy tracking (`EmployeeMatch` vs. field-level `ReconciliationResult`), or 4-pillar quality scoring.
- **Why it is expensive:** Terminated employees remaining `ACTIVE`, compensation mismatches, and missing onboarding records cause payroll rework, compliance exposure, and manual spreadsheet triage.

---

## 3. Target Segments & Ideal Customer Profile (ICP)

| Segment | Fit Assessment | Rationale |
|---|---|---|
| **HRIS Implementation Partners & Oracle Fusion HCM Consultancies** | **Strongest Initial ICP** | Repeatedly manage multi-system migrations, cutovers, and post-go-live reconciliation across client HCM/HRIS landscapes. |
| **HR Technology & People-Ops Integration Startups** | **Strong Partner / Buyer Fit** | Need data-quality validation, drift detection, and reconciliation layers on top of customer HRIS feeds without rebuilding them in-house. |
| **Mid-Market / Enterprise HR Data Integration Teams** | **Strong Direct Fit (Longer Sales Cycle)** | Operate 2+ HR/payroll systems and require audit-ready reconciliation and SLA monitoring; requires enterprise security procurement. |
| **Payroll & HR Outsourcing Providers** | **Moderate Fit** | High discrepancy pain, though often constrained by legacy batch EDI pipelines. |

---

## 4. Value Proposition, Differentiation & Product Boundaries

- **Core Value Proposition:** Detect, quantify, prioritize, and investigate cross-system HR discrepancies before they impact payroll or executive reporting.
- **Key Differentiators:**
  1. **Two-Tier Reconciliation Model:** Distinguishes employee-level match outcomes (`MATCHED`, `MISMATCHED`, `MISSING_IN_SOURCE_A/B`, `DUPLICATE_RECORD`) from field-level discrepancy findings.
  2. **18 Configurable Rules (`VAL-001`–`VAL-018`) + 4-Pillar Quality Score:** Transparent weighted scoring (Completeness 25%, Validity 30%, Uniqueness 20%, Consistency 25%).
  3. **Evidence-Backed AI with Deterministic Fallback:** Separates confirmed DB facts from possible causes; operates reliably via `deterministic-evidence-analyzer` when `GEMINI_API_KEY` is unset.
  4. **Safe-by-Default Architecture:** `ORACLE_HCM_ALLOW_LIVE=false` by default, strict `OrganizationScopedMixin` multi-tenancy, and DB-enforced Celery task idempotency.
- **Product Boundaries:** HCM Intelligence does **not** replace Oracle Fusion HCM, Workday, SAP SuccessFactors, or payroll engines; it is a read/reconcile intelligence layer.

---

## 5. Implemented Capabilities vs. Current Limitations

- **Genuinely Implemented & Tested Locally/CI:** Multi-tenant JWT auth, normalized `Employee`/`Assignment` ingestion, `VAL-001`–`VAL-018` validation, identity resolution, reconciliation, 4-pillar scoring, drift/SLA analytics, deterministic AI fallback, CSV/PDF reports, Celery/Redis idempotency, React `/demo` workflow, Playwright E2E (9/9).
- **Architectural / Unverified Externally:** Live Oracle Fusion HCM sandbox/production (`ORACLE_HCM_ALLOW_LIVE=false`), live Gemini synthesis (`GEMINI_API_KEY=""`), and managed cloud deployment (PostgreSQL/Redis/TLS/APM).
