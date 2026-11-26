# Day 13.1 — Data Intelligence Architecture Assessment
## HCM Intelligence — Enterprise Oracle Fusion HCM Data Quality, Reconciliation & Integration Intelligence

**Date:** 2026-11-27  
**Baseline:** `main` (`c475350`, GitHub Actions Backend CI, Frontend CI, and PostgreSQL 16 + Redis 7 + Celery Worker/Beat Infrastructure Integration all passing)  
**Scope:** Read-only architectural assessment (no code or schema changes in Day 13.1)

---

## 1. Current Architecture

HCM Intelligence is a multi-tenant SaaS platform built on:
- **Backend:** Django 6.1.3 + Django REST Framework 3.18.3 + SimpleJWT + drf-spectacular.
- **Database:** PostgreSQL 16 (staging/CI) with SQLite fallback for lightweight local development.
- **Async / Distributed Execution:** Celery 5.7.0 + Redis 7 + Celery Beat (`task_dispatch_due_schedules`), backed by `BackgroundTaskRun` (DB-enforced active-task partial unique constraint `uniq_active_task_idempotency_per_org`) and `recover_stale_running_tasks()`.
- **Frontend:** React + TypeScript + Vite (lazy-loaded route pages, Recharts visualizations, Toast/Auth context).
- **External Safety Gates:** `ORACLE_HCM_ALLOW_LIVE=false` enforced; `GEMINI_API_KEY` optional with deterministic fallback analyzer.

---

## 2. Implemented Capabilities (Verified Working)

### A. Fully Implemented & Verified
1. **Normalized HR Core Models (`apps/employees/models.py`):**
   - `Employee` (`employee_number`, `first_name`, `last_name`, `full_name`, `email`, `employment_status`, `hire_date`, `effective_date`, `department`, `salary_amount`, `salary_currency`, `raw_payload_json`, `synced_at`).
   - `Assignment` (`external_assignment_id`, `assignment_number`, `assignment_status`, `job_title`, `department`, `legal_employer`, `location`, `manager_employee_number`, `effective_start_date`, `effective_end_date`, `is_primary`).
   - Organization-scoped unique constraints and composite indexes.
2. **Connectors & Idempotent Ingestion (`apps/integrations/connectors.py`):**
   - `MockHRISConnector` (`test_connection` + deterministic `config_json["mock_employees"]` extraction), `GenericRESTConnector`, `OracleFusionHCMConnector` (mocked paginated REST + live safety gate).
   - `ingest_extracted_records()` tracking `created`, `updated`, and `unchanged` counts.
3. **Validation Engine (`apps/quality/services/validation_engine.py`):**
   - Configurable `ValidationRule` + `ValidationResult` covering `VAL-001` through `VAL-010` (missing ID, intra-source duplicate, missing name, email regex, status enum, hire/effective date ordering, salary required/non-negative, assignment status enum).
   - Batched `bulk_create(batch_size=1000)` and `AuditLog` recording.
4. **Identity Resolution & Employee Reconciliation (`identity_resolution.py`, `reconciliation_engine.py`):**
   - O(N) hash-indexed cross-system matching (`EXACT_ID`, `FIELD_MATCH`), intra-source duplicate detection (`POTENTIAL_DUPLICATE`), and missing record detection.
   - `ReconciliationJob` & `ReconciliationResult` comparing `salary_amount`, `employment_status`, `effective_date`, `department`, `email`, and `full_name`.
5. **Analytics, Drift & Scoring (`analytics_engine.py`, `scoring_engine.py`):**
   - SQL-aggregated O(1)-memory `calculate_quality_scores()` (Completeness, Validity, Uniqueness, Consistency).
   - `DataDriftRecord` (`OPEN` / `RECURRING` / `RESOLVED`), `DataQualitySnapshot`, `IntegrationSLAPolicy`, and `ExecutiveAnalyticsView`.
6. **AI Investigation & Reporting (`ai_service.py`, `pdf_reports.py`):**
   - Evidence-gathering `GeminiInvestigationService` with strict JSON validation and deterministic fallback.
   - ReportLab PDF (5 report types) and chunked streaming CSV exports.
7. **Enterprise Reliability, Security & Monitoring:**
   - Org-level tenant isolation, RBAC (`IsOrganizationAdminOrReadOnly`, `IsAnalystOrAdminOrReadOnly`), SSRF-hardened HMAC webhooks, rate limiting, `MonitoringSummaryView` with `check_redis_health()` and cached `check_celery_workers_health()`.

### B. Partially Implemented Capabilities
- **Assignment Validation:** Only `VAL-010` (assignment status enum) exists; lifecycle, primary-assignment cardinality, date overlaps, and manager hierarchy are unchecked.
- **Compensation Validation:** Only presence (`VAL-008`) and `>= 0` (`VAL-009`) exist; currency consistency, zero-salary active employees, and statistical compensation outliers are missing.
- **MockHRIS Assignment Extraction:** `MockHRISConnector.extract_records()` normalizes employees but currently returns `assignments=[]`.
- **AI Remediation:** `AIInvestigation` outputs text `recommended_actions_json`, without structured survivorship rules or field-level patch previews.

---

## 3. Missing Capabilities for Enterprise-Grade Data Intelligence

| Capability Area | Current Gap |
|---|---|
| **Assignment & Lifecycle Validation** | No checks for: (a) `ACTIVE` employee with 0 or >1 `is_primary=True` assignments, (b) `TERMINATED` employee with `ACTIVE` assignment, (c) `effective_end_date < effective_start_date`, (d) overlapping primary assignment date ranges, (e) orphaned or self-referential `manager_employee_number`. |
| **Salary & Compensation Consistency** | No checks for: (a) `$0` salary on active non-leave employees, (b) mixed `salary_currency` anomalies within the same department/legal employer, (c) statistical compensation outliers (IQR / Z-score by department/job). |
| **Department & Org Structure Validation** | No canonical `Department` / `LegalEmployer` reference normalization or cross-system alias mapping (e.g., `"Eng"` vs `"Engineering"`). |
| **Assignment-Level Reconciliation** | `run_reconciliation()` compares only `Employee` fields; `Assignment` attributes (`job_title`, `legal_employer`, `location`, `manager_employee_number`, `assignment_status`, `is_primary`) are not reconciled across systems. |
| **Integration Failure Impact Analysis** | `IntegrationExecution` failures do not compute downstream blast radius (stale employee count, affected departments, SLA breach attribution, or correlation with open drift/validation spikes). |
| **Automated Remediation Playbooks** | No deterministic source-of-truth survivorship engine generating structured, reviewable remediation proposals (`suggested_value`, `winning_source`, `confidence`, `impact_summary`) with human approval state. |
| **Executive Intelligence** | `ExecutiveAnalyticsView` lacks department/legal-employer quality breakdown and financial/payroll exposure metrics for critical compensation/status discrepancies. |

---

## 4. Technical Debt, Architectural Weaknesses & Scalability Risks

1. **Monolithic `if/elif` Rule Dispatch (`validation_engine.py`):** Adding new rules (`VAL-011+`) to a single nested loop does not scale cleanly; a rule-handler registry keyed by `rule_code` / `rule_type` is needed.
2. **In-Memory Record Materialization (`validation_engine.py`, `identity_resolution.py`):** `list(emp_qs)` loads all org employees into Python memory (~142 MB peak at 100K on SQLite). Beyond 250K–500K employees, chunked/partitioned processing or SQL-side pre-filtering will be required.
3. **Per-Record Ingestion Queries (`connectors.py:ingest_extracted_records`):** Performs `Employee.objects.filter(...).first()` and `.create()`/`.save()` per employee (`O(N)` DB round-trips) rather than bulk prefetching existing records by `external_record_id` and using `bulk_create`/`bulk_update`.
4. **Destructive Clear of `OPEN` Results (`validation_engine.py:52-57`):** Deleting and recreating all `OPEN` `ValidationResult` rows on every scan loses `first_detected_at` continuity for recurring validation failures (unlike `DataDriftRecord` which tracks `first_detected_at` and `occurrence_count`).
5. **Free-Text `department` & `legal_employer`:** Lack of normalization/mapping tables causes noisy false-positive `FIELD_MISMATCH` results during cross-system reconciliation.

---

## 5. Differentiation & Recommended Architecture Improvements

To differentiate **HCM Intelligence** from generic ETL/iPaaS tools (which merely move rows and log HTTP status):
1. **HR-Domain Semantic Intelligence:** Understand Oracle Fusion HCM semantics (Person vs Assignment, Primary Flag cardinality, Effective-Dated lifecycle, Manager hierarchy integrity, Compensation currency/outlier coherence).
2. **Evidence-Linked Root Cause + Remediation Playbooks:** Pair every discrepancy with deterministic survivorship recommendations (e.g., *"Oracle Fusion HCM is authoritative for `employment_status`; Workday is lagging by 14 days"*) plus optional Gemini narrative synthesis.
3. **Blast-Radius & Financial Risk Quantification:** Report not just "42 errors", but *"$3.8M in active payroll has cross-system compensation/status drift across 3 legal employers."*

---

## 6. Prioritized Implementation Roadmap

| Phase | Milestone | Key Deliverables |
|---|---|---|
| **Day 13.2** | **Advanced Lifecycle, Assignment & Compensation Validation** | Refactor `validation_engine.py` to a rule-handler registry; add `VAL-011`..`VAL-018` (primary assignment cardinality, terminated-with-active-assignment, assignment date validity/overlaps, manager hierarchy integrity, compensation currency/zero-salary/outlier checks); support `mock_assignments` in `MockHRISConnector`. |
| **Day 13.3** | **Assignment-Level Reconciliation & Org Taxonomy Mapping** | Extend `reconciliation_engine.py` to reconcile `Assignment` fields (`job_title`, `legal_employer`, `location`, `manager_employee_number`, `assignment_status`) and add configurable `DepartmentMapping` / value normalization. |
| **Day 13.4** | **Integration Impact Analysis & Remediation Playbooks** | Add `IntegrationImpact` blast-radius scoring on failed/stale `IntegrationExecution`s and deterministic `RemediationRecommendation` proposals (read-only human-in-the-loop approval). |
| **Day 13.5** | **Executive Risk Intelligence & Ingestion Bulk Optimization** | Add department/legal-employer quality heatmaps + payroll risk exposure to `ExecutiveAnalyticsView` & frontend; optimize `ingest_extracted_records()` with bulk prefetch + `bulk_create`/`bulk_update`. |

---

## 7. Testing Strategy

- **Unit & Domain Tests (SQLite + Eager):** Deterministic tests for every new validation rule (`VAL-011`..`VAL-018`), assignment reconciliation, blast-radius calculation, remediation proposal generation, and tenant isolation.
- **Connector Regression Tests:** Verify `MockHRISConnector` with both `mock_employees` and `mock_assignments` through `task_sync_data_source`.
- **Cloud CI Integration (GitHub Actions):** Continue running full Django suite + `verify_cloud_infrastructure.py` against PostgreSQL 16 + Redis 7 + 2 Celery Workers + Beat.
- **Safety Invariants:** Maintain `ORACLE_HCM_ALLOW_LIVE=false`, empty `GEMINI_API_KEY` in CI, zero real employee PII, and zero weakening of existing 71 backend / 1 frontend tests.

---

## 8. Expected Enterprise Value

- **Payroll & Compliance Protection:** Catches terminated-but-active assignments, duplicate primary assignments, and compensation/currency drift *before* payroll runs.
- **Faster Triage (MTTR):** Replaces manual spreadsheet VLOOKUPs across Oracle Fusion HCM and downstream HRIS/Payroll systems with automated, evidence-backed root cause + survivorship recommendations.
- **Auditability:** Full `AuditLog`, `DataDriftRecord`, `DataQualitySnapshot`, and `BackgroundTaskRun` lineage for SOX/ISO HR controls.

---

## Proposed Day 13.2 Implementation Milestone

**Day 13.2 — Advanced Lifecycle, Assignment & Compensation Validation Engine:**
1. Refactor `backend/apps/quality/services/validation_engine.py` into a clean, extensible rule-handler registry.
2. Implement enterprise HR validation rules (`VAL-011` through `VAL-017`):
   - `VAL-011`: Active employee missing primary assignment (`is_primary=True`)
   - `VAL-012`: Multiple active primary assignments on a single employee
   - `VAL-013`: Terminated employee holding an `ACTIVE` assignment
   - `VAL-014`: Assignment `effective_end_date < effective_start_date` or `effective_start_date < employee.hire_date`
   - `VAL-015`: Broken or self-referential `manager_employee_number` hierarchy
   - `VAL-016`: Active employee with zero salary (`salary_amount == 0`) or missing `salary_currency`
   - `VAL-017`: Compensation currency mismatch / statistical outlier within organization
3. Extend `MockHRISConnector.extract_records()` to support `mock_assignments` alongside `mock_employees` for deterministic end-to-end testing.
4. Add comprehensive unit and API tests without altering existing `VAL-001`..`VAL-010` behavior.
