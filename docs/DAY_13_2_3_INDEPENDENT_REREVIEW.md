# Day 13.2.3 — Independent Technical Re-Review
## HCM Intelligence — Verification of Day 13.2.2 Remediation

**Date:** 2026-11-27  
**Baseline:** `main` (`c475350`), reviewing uncommitted Day 13.2–13.2.2 changes  
**Mode:** Read-only independent re-review (no code changes, no commit, no push)  

---

## Final Recommendation

**`READY FOR PUBLICATION`**

All High and Medium defects identified in Day 13.2.1 (`B1`, `B2`, `B3`, currency authority, and missing boundary tests) have been verified as resolved in the actual code (`validation_engine.py`, `connectors.py`, `tasks.py`, `tests_advanced_validation.py`). Remaining items are minor, non-blocking architectural limitations documented below.

---

## 1. Resolution of Original Day 13.2.1 Findings

| Finding | Resolution Verified in Code | Evidence |
|---|---|---|
| **H1: `VAL-018` mixed currencies & non-robust mean/stdev** | **Resolved** | `dept_currency_salary_stats` keyed by `(dept_key, curr)`, `org_currency_salary_stats` keyed by `curr`, using `_compute_median_mad()` + modified Z-score `0.6745 * abs(x - med) / mad`. Tested with mixed `USD` + `INR` in `test_val_018_currency_safe_median_mad_and_skewed_distributions`. |
| **M1: `VAL-017` dominant currency treated as authoritative** | **Resolved** | `allow_dominant_fallback` defaults to `False`. Explicit `expected_currency` emits authoritative mismatch; opt-in fallback emits `"Non-authoritative currency variance (review only): ..."`, and tied currencies return `""`. |
| **M2: Standalone `mock_assignments` skipped** | **Resolved** | `tasks.py` invokes `ingest_extracted_records()` when `extraction.employees or extraction.assignments`; `connectors.py` performs a single batched `Employee.objects.filter(organization=organization, data_source=data_source, external_record_id__in=...)` and logs `AuditLog(action="ASSIGNMENT_INGESTION_SKIPPED")` on missing/cross-tenant references. |
| **M3: `VAL-014` `elif` short-circuiting** | **Resolved** | Changed to independent `if` checks; `test_val_014_reports_both_concurrent_date_violations` confirms both findings are emitted. |
| **L1/Missing Tests** | **Resolved** | Added tests for `VAL-012` same-day transitions (`allow_same_day_transition`), future-dated assignments (`VAL-011`), `VAL-016` missing currency, `VAL-017` ties/authority, `VAL-018` mixed `USD`/`INR`, standalone `mock_assignments` + updates, and `VAL-001`..`VAL-010` registry smoke test. |

---

## 2. Specific Re-Review Verification

### 2.1 `VAL-018` Behavior on `[50000, 50000, 50000, 50000, 50000, 200000]` & IQR Evaluation
- For `[50000, 50000, 50000, 50000, 50000, 200000]` (`n=6`):
  - `median = 50000.0`, `abs_devs = [0, 0, 0, 0, 0, 150000]`, `MAD = 0.0`.
  - `_val_018_compensation_outlier` hits `if mad <= 0.0: return` and safely skips without division by zero.
  - **IQR evaluation:** For this exact distribution, `Q1 = 50000` and `Q3 = 50000`, so `IQR = Q3 - Q1 = 0.0` as well. Thus, an IQR fallback would **also** be `0.0` whenever >75% of values are identical. Safely skipping `MAD == 0` avoids division by zero and avoids false positives on fixed-step pay grades.

### 2.2 `VAL-015` Manager Hierarchy & Performance
- Verified self-references, missing managers, cross-source managers (via org-wide `org_employees_by_number`), terminated managers, and cross-org isolation.
- Constant `O(1)` DB queries per `run_validation_scan()` (`5` SELECTs + `1` DELETE + batched `bulk_create` + `1` `AuditLog` INSERT); `O(1)` dict lookups per employee.

---

## 3. Newly Discovered Non-Blocking Observations (Low)

1. **No dedicated `result_type` / `is_informational` column on `ValidationResult`:** Informational anomalies (`VAL-017` non-authoritative variance, `VAL-018` statistical anomaly) are distinguished in `error_description` and by `ValidationRule.severity` rather than a separate API boolean/enum field (intentional to avoid schema migrations in Day 13.2).
2. **`IntegrationExecution` counts reflect employees only:** `SyncCounts.assignments_skipped` is recorded in `AuditLog(action="ASSIGNMENT_INGESTION_SKIPPED")`, while `IntegrationExecution.records_extracted/created/updated/unchanged` remain employee-level counters.
3. **`VAL-015` manager check:** Checks `employment_status == "TERMINATED"` across org records, not whether an `ACTIVE` manager also holds a currently active assignment.

---

## 4. Validation Results

| Check | Result | Notes |
|---|---|---|
| `python manage.py check` | `System check identified no issues (0 silenced).` | Clean |
| `python manage.py makemigrations --check --dry-run` | `No changes detected` | No schema changes |
| `python manage.py test` (Local SQLite) | `Ran 83 tests in 23.246s — OK (skipped=1)` | `CeleryRedisBrokerIntegrationTests` skipped locally (Redis offline) |
| `npm test -- --run` (`frontend`) | `1 passed (1)` | `src/App.test.tsx` |
| `npm run build` (`frontend`) | `✓ built in 493ms` | `tsc && vite build` |

---

**FINAL RECOMMENDATION: `READY FOR PUBLICATION`**
