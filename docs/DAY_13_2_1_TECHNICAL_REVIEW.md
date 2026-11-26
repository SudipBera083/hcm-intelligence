# Day 13.2.1 — Independent Technical Review
## HCM Intelligence — Uncommitted Day 13.2 Implementation

**Date:** 2026-11-27  
**Baseline:** `main` (`c475350`), reviewing uncommitted Day 13.2 changes (`validation_engine.py`, `connectors.py`, `tests_advanced_validation.py`, `DAY_13_2_ADVANCED_VALIDATION_ENGINE_REPORT.md`)  
**Mode:** Read-only review (no code changes, no commit, no push)  

---

## Executive Recommendation

**Final Recommendation: `NEEDS REMEDIATION`**

The Day 13.2 rule-registry architecture (`RULE_REGISTRY`, `ValidationContext`) and core lifecycle semantics (`VAL-011`–`VAL-015`) are well-structured, deterministic, and backwards-compatible. However, the review identified **1 High** and **3 Medium** defects in compensation statistics (`VAL-018` mixing currencies and using non-robust mean/stdev on skewed salaries), currency authority (`VAL-017` treating dominant currency as expected/authoritative), and standalone `mock_assignments` ingestion (`ingest_extracted_records()`), plus several missing boundary tests.

---

## 1. Findings by Severity

### High
1. **`VAL-018` mixes multiple currencies into a single `mean`/`stdev` baseline (`validation_engine.py`):**
   - `dept_salaries` and `org_salaries` aggregate `float(org_emp.salary_amount)` grouped only by `department` / `organization`, ignoring `salary_currency`.
   - In a multi-currency organization (e.g., `USD` and `JPY` or `INR`), mixing raw numeric salaries without currency grouping produces corrupted `mean`/`stdev` values, causing false-positive anomalies or masking genuine outliers.
   - Additionally, mean/stdev (`z_score`) is vulnerable to **masking** in highly skewed salary distributions (one extreme outlier inflates `stdev` enough to hide moderate outliers or itself); median + MAD (or IQR) is far more robust, or `VAL-018` should group by `(department, currency)` / `(org, currency)`.

### Medium
2. **`VAL-017` treats dominant currency as authoritative (`validation_engine.py`):**
   - When `expected_currency` is not configured in `rule_config_json`, `_val_017_currency_inconsistency` falls back to `dept_dominant_currency` or `org_dominant_currency` and labels it `"expected department '...' currency '...'"`.
   - In global enterprises with legitimate multi-currency departments, dominant currency is **not** authoritative and produces false positives. Dominant-currency fallback should either require explicit `expected_currency` / `allow_dominant_fallback=True` or be clearly labeled as a non-authoritative variance notice.
3. **`ingest_extracted_records()` silently skips standalone `mock_assignments` (`connectors.py`):**
   - `ingest_extracted_records()` resolves `emp = emp_by_ext.get(asg_item["employee_external_id"])` solely from employees present in the *current* `extraction.employees` batch.
   - If `MockHRISConnector` is configured with `mock_assignments` only (referencing employees already ingested in an earlier sync, with `mock_employees` omitted), `emp_by_ext` is empty and all assignments are silently skipped.
4. **`VAL-014` `elif` short-circuiting hides concurrent date errors (`validation_engine.py:336-361`):**
   - Using `elif` between `effective_end_date < effective_start_date` and `effective_start_date < hire_date` hides the second violation when an assignment has both errors.

### Low
5. **`VAL-012` inclusive same-day boundary & malformed date ranges (`_ranges_overlap`):**
   - `_ranges_overlap` uses `start_1 <= end_2 and start_2 <= end_1`, so a same-day transition (`end_1 == start_2`, e.g., `2025-12-31` and `2025-12-31`) is flagged as a 1-day overlap, and malformed assignments where `end < start` are still included in pairwise overlap checks.
6. **Inclusive `as_of_date` vs future-dated assignments:**
   - `_is_assignment_effective_on` correctly excludes future-dated assignments (`effective_start_date > as_of_date`) and historical assignments (`effective_end_date < as_of_date`), with inclusive endpoints `[start, end]`. However, `VAL-014` evaluates all assignments regardless of effective dates (appropriate for data hygiene), while `VAL-015` skips non-active or non-effective assignments (appropriate for current-state manager checks).

---

## 2. Confirmed Bugs

| # | Location | Bug |
|---|---|---|
| B1 | `validation_engine.py` (`run_validation_scan`, `_val_018_compensation_outlier`) | `dept_salaries` / `org_salaries` mix distinct `salary_currency` values into one mean/stdev calculation. |
| B2 | `connectors.py` (`ingest_extracted_records`) | `mock_assignments` referencing pre-existing employees without `mock_employees` in the same payload are silently skipped because `emp_by_ext` is only populated from `extraction.employees`. |
| B3 | `validation_engine.py:351` (`_val_014_invalid_assignment_dates`) | `elif` suppresses `effective_start_date < hire_date` when `effective_end_date < effective_start_date` is also true. |

---

## 3. Potential False Positives

1. **`VAL-017` multi-currency departments:** Flagging `EUR` or `GBP` employees against a `USD` majority as `"differs from expected ... currency"` when `expected_currency` was never configured.
2. **`VAL-018` multi-currency or skewed salaries:** Cross-currency numeric mixing (e.g., `JPY` vs `USD`) and non-normal/bimodal pay bands (e.g., IC vs Executive in the same department).
3. **`VAL-012` same-day transitions:** HR systems that set old assignment `effective_end_date == new_start_date` instead of `new_start_date - 1 day`.

---

## 4. Missing Tests (`backend/apps/quality/tests_advanced_validation.py`)

| Gap | Description |
|---|---|
| Future-dated assignments | No test verifying `effective_start_date > as_of_date` is excluded from `VAL-011`, `VAL-013`, and `VAL-015`. |
| Same-day transitions & open-ended overlaps | No explicit test for `end_1 == start_2` or bounded + open-ended (`effective_end_date=None`) overlap. |
| `VAL-016` missing `salary_currency` | `salary_amount == 0` is tested, but `salary_currency=""` with non-zero salary is not tested. |
| `VAL-017` explicit `expected_currency` & tied currencies | Neither `cfg["expected_currency"]` nor a 50/50 currency tie is tested. |
| `VAL-018` mixed currencies & skewed distribution | No test for multi-currency isolation in `VAL-018` or highly skewed salary distributions. |
| `MockHRISConnector` assignment updates & standalone sync | Repeated sync tests `unchanged=1`, but does not test updating an existing assignment's `job_title`/`manager_employee_number` or syncing `mock_assignments` alone. |
| `VAL-001`..`VAL-010` regression in `tests_advanced_validation.py` | Existing `tests.py` covers `VAL-004`/`VAL-010`, and `VAL-001`..`VAL-010` handlers exist, but a unified smoke test running `VAL-001`..`VAL-010` through the refactored registry would strengthen regression confidence. |

---

## 5. Performance Concerns

- **Query Count (`ValidationContext`):** Constant `O(1)` DB queries per `run_validation_scan()` (reads `rules`, `employees`, `org_employees` with `.only(...)`, `assignments`, plus `DELETE` + `bulk_create(batch_size=1000)` + `AuditLog`). No N+1 queries.
- **Assignment Lookup Complexity:** `O(1)` dict lookup via `assignments_by_emp[emp.id]`.
- **Pairwise Overlap (`VAL-012`):** `O(k²)` where `k` is active primary assignments per employee (negligible for `k <= 5`).
- **Memory Usage:** Materializing `employees` and `org_employees` as Python lists is `O(N)` memory (~140 MB at 100K); acceptable for current baseline, chunking recommended above 250K employees.

---

## 6. Recommended Fixes

1. **Currency-group `VAL-018` & use robust IQR/MAD or currency-partitioned stats:** Key `dept_salaries` by `(dept_key, currency)` and `org_salaries` by `currency` (never mixing currencies), and consider robust median/MAD (with safe `stdev == 0` / `MAD == 0` guard) for skewed distributions.
2. **Fix `VAL-017` authority semantics:** Require explicit `expected_currency` in `rule_config_json` for authoritative enforcement, or clearly mark dominant-currency deviations as informational/unconfirmed variance rather than `"expected"`.
3. **Fix standalone `mock_assignments` lookup in `ingest_extracted_records()`:** When `asg_item["employee_external_id"]` is not in `emp_by_ext`, prefetch missing `Employee` records for `(organization, data_source, external_record_id__in=...)` from the database before skipping.
4. **Change `elif` to `if` in `VAL-014`:** Report both `end < start` and `start < hire_date` when both occur on the same assignment.
5. **Expand `tests_advanced_validation.py`:** Add tests for all gaps listed in Section 4.

---

**Final Recommendation: `NEEDS REMEDIATION`** — Apply the 4 targeted fixes and missing tests above before publishing Day 13.2.
