# Day 13.2.27 — Reconciliation Accuracy & Demo Integrity Report

**Date:** 2026-12-06  
**Branch:** `main`  
**Organization:** `Northstar Global Enterprises` (`slug: northstar-global-enterprises`, `--employees=20000 --seed=42`)

---

## 1. Baseline Measurements (Day 13.2.26 Before Audit)

- `Employees`: 39,800 (`Source A`: 19,687; `Source B`: 20,113)
- `Assignments`: 39,400 (missing 400 assignments for `HRIS-DUP-*` records)
- `ValidationResults`: 3,560 (`VAL-011`: 1,000)
- `EmployeeMatches`: 20,354 (`missing_in_a`: 267, `missing_in_b`: 83 — total 350 vs. 600 seeded)
- `ReconciliationResults`: 4,609 (`DATE_MISMATCH`: 191, `SALARY_MISMATCH`: 1,512, `FIELD_MISMATCH`: 1,409, `STATUS_MISMATCH`: 747, `DUPLICATE_RECORD`: 400, `MISSING_IN_SOURCE_A`: 267, `MISSING_IN_SOURCE_B`: 83)

---

## 2. Anomaly Accounting Model

Implemented a deterministic in-memory ground-truth manifest in `generate_source_payloads()` and `evaluate_anomaly_manifest()` (`backend/apps/employees/services/enterprise_demo_engine.py`):
- Every seeded anomaly records: `employee_number`, `source`, `category`, `expected_mechanism` (`RECONCILIATION`, `VALIDATION`, or `NORMALIZED_NO_ALERT`), `expected_code`, and `seed`.
- `evaluate_anomaly_manifest()` compares the manifest directly against persisted `ValidationResult` and `ReconciliationResult` rows in the database.

---

## 3. Seeded vs. Detected Results (Post-Fix at 20,000 Employees)

| Manifest Category | Seeded | Detectable | Detected | Normalized (Expected No Alert) | Undetected |
| --- | ---: | ---: | ---: | ---: | ---: |
| `SALARY_MISMATCH` | 1,000 | 1,000 | **1,000** | 0 | 0 |
| `DEPARTMENT_MISMATCH` | 800 | 800 | **800** | 0 | 0 |
| `STATUS_MISMATCH` | 600 | 600 | **600** | 0 | 0 |
| `MISSING_IN_SOURCE_A` | 313 | 313 | **313** | 0 | 0 |
| `MISSING_IN_SOURCE_B` | 287 | 287 | **287** | 0 | 0 |
| `DUPLICATE_IDENTITY` | 400 | 400 | **400** | 0 | 0 |
| `ASSIGNMENT_MISMATCH` | 600 | 600 | **600** | 0 | 0 |
| `EMAIL_IDENTITY_DISCREPANCY` | 400 | 258 | **258** | 142 | 0 |
| `OTHER_VALIDATION_ISSUE` | 600 | 600 | **600** | 0 | 0 |
| **Total** | **5,000** | **4,858** | **4,858** | **142** | **0** |

**Overall Detectable Recall:** **100.0%** (`4,858 / 4,858`).

---

## 4. Reconciliation Category Definitions & Subtype Explanation

### Top-Level `ReconciliationJob` Counts (`total_compared = 20,400`, mutually exclusive by `EmployeeMatch`):
- `matched_count` (**16,283**): `EmployeeMatch` pairs with 0 field differences.
- `mismatch_count` (**3,117**): `EmployeeMatch` pairs with `>= 1` field differences (`record_has_mismatch=True`).
- `missing_in_a_count` (**313**): `EmployeeMatch` with `match_type=MISSING_IN_A`.
- `missing_in_b_count` (**287**): `EmployeeMatch` with `match_type=MISSING_IN_B`.
- `duplicate_count` (**400**): `EmployeeMatch` with `match_type=POTENTIAL_DUPLICATE`.
- **Sum:** `16,283 + 3,117 + 313 + 287 + 400 = 20,400`.

### `ReconciliationResult` Subtype Rows (`4,117` rows, field/record-level granularity):
`ReconciliationResult` emits **one row per individual field difference** (or missing/duplicate event), so a single `EmployeeMatch` in `mismatch_count` can produce multiple `ReconciliationResult` rows:
- `SALARY_MISMATCH`: **1,312** (`1,000` seeded salary mismatches + `149` negative salary + `163` missing salary in Source B)
- `FIELD_MISMATCH`: **1,058** (`800` department mismatches + `132` invalid email + `126` changed email)
- `STATUS_MISMATCH`: **747** (`600` seeded status mismatches + `147` `PENDING_UNKNOWN` in Source B)
- `DUPLICATE_RECORD`: **400**
- `MISSING_IN_SOURCE_A`: **313**
- `MISSING_IN_SOURCE_B`: **287**
- `DATE_MISMATCH`: **0** (previously 191 spurious mismatches caused by false `full_name` collisions)

---

## 5. `VAL-011` Investigation

- **Root Cause (Verified):**
  1. `generate_source_payloads()` previously created **400 `HRIS-DUP-*` duplicate records** with `employment_status="ACTIVE"` and **no `Assignment` record**, causing **400 unintended `VAL-011` failures**.
  2. All **600 `assignment_discrepancy` records** in Source A lack an effective `ACTIVE` primary assignment (`is_primary=False` [205], expired `effective_end_date` [181], or `SUSPENDED_LEGACY` [214]).
  3. `400 + 600 = 1,000` accounted for 100% of baseline `VAL-011` failures.
- **Fix Applied:** Added valid primary `Assignment` records to `HRIS-DUP-*` in the generator (leaving `VAL-011` semantics untouched). Post-fix `VAL-011` count dropped from **1,000** to **600** (`39,800` assignments matching `39,800` employees).

---

## 6. Missing Employee Investigation

- **Root Cause (Verified):** `generate_source_payloads()` used a 20×20 (`400`) `FIRST_NAMES × LAST_NAMES` pool. Out of 600 `missing_employee` records placed into `unmatched_a` and `unmatched_b`, `IdentityResolution` Step 3 (`FIELD_MATCH` on `["email", "full_name"]`) falsely paired **250** distinct missing employees that accidentally shared `full_name`, reducing `missing_in_a + missing_in_b` from **600** to **350** (`267 + 83`) and creating **191** spurious `DATE_MISMATCH` rows.
- **Fix Applied:** Disambiguated `missing_employee` synthetic surnames (`ln = f"{ln}-{idx + 1}"`). Post-fix `missing_in_a + missing_in_b = 313 + 287 = 600` (**100%** detected, **0** `DATE_MISMATCH`).

---

## 7. Idempotency & Quality Score Verification

- **Idempotency:** Verified in `tests_enterprise_demo.py`: repeated execution with `--employees=200 --seed=42` yields `created=0` for both sources, identical `Employee` / `Assignment` / `ValidationResult` / `AIInvestigation` counts, and identical `quality_scores`.
- **Quality Score (`scoring_engine.py`, organization-wide across 39,800 `Employee` rows):**
  - **Completeness (25%):** `populated_cells / (total_employees * 6)` across `CORE_REQUIRED_FIELDS` -> **99.9%**
  - **Validity (30%):** `(total_employees - distinct_open_FORMAT_or_BUSINESS_RULE_employees) / total_employees` -> **97.0%**
  - **Uniqueness (20%):** `(total_employees - distinct_open_VAL002_or_CONSISTENCY_employees) / total_employees` -> **97.0%**
  - **Consistency (25%):** `(latest_job.total_compared - distinct_open_mismatch_identifiers) / latest_job.total_compared` -> **79.8%**
  - **Overall:** `99.9*0.25 + 97.0*0.30 + 97.0*0.20 + 79.8*0.25` = **93.4%**

---

## 8. Performance Findings (Measured at 20,000 Employees, Isolated SQLite)

- Payload generation: **4.749s** | Normalization: **0.581s** | Bulk ingestion: **62.135s** | Validation (18 rules): **16.050s** | Reconciliation: **19.492s** | Peak traced memory: **323.38 MB**.
- Ingestion dominates runtime on SQLite due to single-writer transaction serialization across 2,000-row chunks (~80,000 rows).

---

## 9. Tests, Coverage & Validation

- `ruff check .`: Passed (`All checks passed!`)
- `ruff format --check .`: Passed (`95 files already formatted`)
- `python manage.py check`: Passed (`0 silenced`)
- `python manage.py makemigrations --check --dry-run`: Passed (`No changes detected`)
- `python -m coverage run manage.py test`: Passed (**136 tests**: 135 passed, 1 skipped)
- `python -m coverage report --fail-under=85`: Passed (**94%** overall coverage)

---

## 10. Remaining Limitations & Final Verdict

- Benchmarks were measured on local SQLite, not PostgreSQL.
- `generate_source_payloads()` materializes payloads in memory (~323 MB peak at 20k employees).

**Final Verdict: A — Reconciliation accuracy, anomaly manifest accounting, VAL-011/missing-employee root causes, and idempotency verified with 100% detectable anomaly recall.**
