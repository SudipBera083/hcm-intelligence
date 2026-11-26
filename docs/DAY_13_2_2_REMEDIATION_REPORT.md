# Day 13.2.2 — Targeted Defect Remediation Report
## HCM Intelligence — Day 13.2.1 Review Findings Resolved

**Date:** 2026-11-27  
**Baseline:** `c475350` (Day 13.2–13.2.2 changes uncommitted and unpushed)  
**Final Status:** **`READY FOR INDEPENDENT REVIEW`**

---

## 1. Remediated Findings

### Fix 1 — `VAL-018` Currency-Safe Compensation Analysis (`backend/apps/quality/services/validation_engine.py`)
- **Original Finding:** `dept_salaries` and `org_salaries` mixed distinct `salary_currency` values into one `mean`/`stdev` calculation, and mean/stdev was sensitive to masking on skewed distributions.
- **Root Cause:** Salary aggregation was keyed only by `department` without `salary_currency`.
- **Fix Implemented:**
  - Grouped salary baselines strictly by `(department, salary_currency)` (`dept_currency_salary_stats`) and `salary_currency` (`org_currency_salary_stats`).
  - Replaced `mean`/`stdev` with robust **Median + MAD** (`_compute_median_mad`) and modified Z-score (`0.6745 * |x - median| / MAD`, default `z_threshold=3.5`, `min_sample_size=5`).
  - Safely skips `n < min_sample_size`, `MAD == 0.0`, and null/zero/negative/missing-currency salaries.
  - Findings are explicitly phrased as `"Statistical compensation anomaly (review recommended, not a confirmed error): ..."`.
- **Limitation:** When >50% of salaries in a currency group are identical (`MAD == 0`), MAD-based detection cannot flag outliers and safely skips rather than dividing by zero.

### Fix 2 — `VAL-017` Currency Authority (`backend/apps/quality/services/validation_engine.py`)
- **Original Finding:** Dominant currency was treated as authoritative (`"expected"`) when `expected_currency` was absent.
- **Fix Implemented:**
  - Added `allow_dominant_fallback` config option (default **`False`**).
  - Explicit `expected_currency` produces an authoritative mismatch finding.
  - When `expected_currency` is absent and `allow_dominant_fallback=True`, clear non-tied dominant currency deviations emit `"Non-authoritative currency variance (review only): ..."`.
  - When `expected_currency` is absent and `allow_dominant_fallback=False` (default), no currency violation is emitted.

### Fix 3 — Standalone `mock_assignments` Ingestion (`connectors.py`, `tasks.py`)
- **Original Finding:** `ingest_extracted_records()` only resolved `employee_external_id` from `emp_by_ext` (current batch), and `_run_sync_for_source()` skipped ingestion when `extraction.employees` was empty.
- **Fix Implemented:**
  - Updated `_run_sync_for_source()` (`backend/apps/integrations/tasks.py`) to call `ingest_extracted_records()` when `extraction.employees or extraction.assignments`.
  - Added a single batched fallback query in `ingest_extracted_records()` (`connectors.py`) scoped strictly by `(organization, data_source, external_record_id__in=missing_emp_ext_ids)`.
  - Added `SyncCounts.assignments_skipped` and `AuditLog(action="ASSIGNMENT_INGESTION_SKIPPED")` when an assignment references a missing or cross-tenant/cross-source employee.

### Fix 4 — `VAL-014` Multiple Concurrent Date Violations (`validation_engine.py`)
- Replaced `elif` with independent `if` statements so assignments with both `effective_end_date < effective_start_date` and `effective_start_date < employee.hire_date` emit both findings.

### Fix 5 — `VAL-012` Effective-Date Boundaries (`validation_engine.py`)
- Documented Oracle Fusion inclusive `[start, end]` convention.
- Added `allow_same_day_transition` config option (default `False` preserving strict inclusive overlap; `True` permits exact `end_1 == start_2` handoffs).
- Excluded malformed ranges (`effective_end_date < effective_start_date`) from `VAL-012` overlap checks (handled by `VAL-014`).

---

## 2. Expanded Test Coverage (`backend/apps/quality/tests_advanced_validation.py`)

Added and updated tests covering:
- `VAL-017` explicit `expected_currency`, `allow_dominant_fallback=False` default, opt-in non-authoritative variance, and 50/50 ties.
- `VAL-016` missing `salary_currency` on active non-zero salary.
- `VAL-018` mixed `USD` + `INR` in same department, genuine `USD` and `INR` outliers, small sample, and zero MAD.
- `VAL-014` both concurrent date errors reported simultaneously.
- `VAL-012` strict vs `allow_same_day_transition=True` and future-dated assignments (`VAL-011`).
- Standalone `mock_assignments` sync without `mock_employees`, assignment updates without duplicates, and `ASSIGNMENT_INGESTION_SKIPPED` audit logging.
- `VAL-001`..`VAL-010` registry regression smoke test.

---

## 3. Validation & Performance Summary

- **Query & Memory Complexity:** Currency-specific stats are computed in a single `O(N)` pass over `org_employees` (`O(1)` DB queries total). Standalone assignment resolution uses a single `external_record_id__in` query (no N+1 queries).
- `python manage.py check` → `System check identified no issues (0 silenced).`
- `python manage.py makemigrations --check --dry-run` → `No changes detected`
- `python manage.py test` (Local SQLite) → `Ran 83 tests in 23.252s — OK (skipped=1)` (`CeleryRedisBrokerIntegrationTests` skipped locally because Redis is offline)
- `npm test -- --run` (`frontend`) → `1 passed (1)`
- `npm run build` (`frontend`) → `✓ built in 534ms`

---

**FINAL STATUS: `READY FOR INDEPENDENT REVIEW`**
