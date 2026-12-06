# Day 13.2.26 — Enterprise Synthetic HR Data & Demo Engine Report

**Date:** 2026-12-06  
**Branch:** `main`  
**Organization:** `Northstar Global Enterprises` (`slug: northstar-global-enterprises`, `industry: SYNTHETIC_ENTERPRISE_DEMO`)  
**Safety Posture:** Synthetic data only; `ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""` (deterministic fallback), zero external API calls.

---

## 1. Synthetic Enterprise Architecture

The Enterprise Synthetic HR Demo Engine (`backend/apps/employees/services/enterprise_demo_engine.py` + `generate_enterprise_demo.py`) models a realistic two-system enterprise HR landscape:
- **Source A (`Northstar Oracle Fusion HCM (Synthetic)`):** Generates Oracle Fusion REST-style worker payloads (`PersonId`, `PersonNumber`, `WorkEmail`, `DepartmentName`, `AssignmentStatus`, `SalaryAmount`, nested `assignments`) normalized in 2,000-record chunks through `OracleFusionHCMConnector._normalize_page_items()`.
- **Source B (`Northstar Global HRIS (Synthetic)`):** Generates independent HRIS payloads (`external_record_id`, `employee_number`, `email`, `department`, `salary_amount`, standalone assignments) normalized in 2,000-record chunks through `MockHRISConnector.extract_records()`.
- **Source Data Separation:** Rather than storing 20,000-record JSON blobs in `DataSource.config_json` (which would bloat database JSON columns to tens of megabytes), payloads are generated in memory and streamed in 2,000-record chunks through the connector normalization layer and `bulk_upsert_extraction()`, recording `IntegrationExecution` history for each source.

---

## 2. Data Source Design & Employee Distribution

- **Requested Logical Employees:** `20,000` (`--seed 42`)
- **Source A (`Northstar Oracle Fusion HCM (Synthetic)`):** `19,687` employees extracted & created
- **Source B (`Northstar Global HRIS (Synthetic)`):** `20,113` employees extracted & created (includes 400 intra-source duplicate identities)
- **Database Totals Created:**
  - `Employee`: **39,800**
  - `Assignment`: **39,400**
  - `IntegrationExecution`: **2**
  - `ValidationRule`: **18** (`VAL-001`..`VAL-018`)
  - `ValidationResult`: **3,560**
  - `EmployeeMatch`: **20,354**
  - `ReconciliationResult`: **4,609**
  - `AIInvestigation`: **3**

---

## 3. Anomaly Distribution (Seeded vs. Detected)

| Category | Share | Seeded Records | Primary Expected Detection Mechanism |
| --- | ---: | ---: | --- |
| Clean matching employees | 75% | 15,000 | Reconciliation `matched_count` |
| Salary discrepancies | 5% | 1,000 | Reconciliation `SALARY_MISMATCH` |
| Department discrepancies | 4% | 800 | Reconciliation `FIELD_MISMATCH` |
| Employment status discrepancies | 3% | 600 | Reconciliation `STATUS_MISMATCH` |
| Missing employees (one source) | 3% | 600 | Identity Resolution / Reconciliation `MISSING_IN_SOURCE_A` / `B` |
| Duplicate identities | 2% | 400 | `VAL-002` + Reconciliation `DUPLICATE_RECORD` |
| Assignment discrepancies | 3% | 600 | `VAL-010`, `VAL-011`, `VAL-014`, `VAL-015` |
| Email & identity discrepancies | 2% | 400 | `VAL-004` + Reconciliation `FIELD_MISMATCH` |
| Other controlled inconsistencies | 3% | 600 | `VAL-005`, `VAL-008`, `VAL-009`, `VAL-018` |

---

## 4. Generation Command Usage

```bash
# Full 20,000-employee demo
python manage.py generate_enterprise_demo --employees 20000 --seed 42

# Dry-run without DB writes
python manage.py generate_enterprise_demo --employees 20000 --seed 42 --dry-run

# Safe reset (requires explicit confirmation)
python manage.py generate_enterprise_demo --reset --confirm-reset
```

---

## 5. Validation & Reconciliation Findings (Measured at 20,000 Employees)

### Validation Findings (`3,560` failures across `39,800` records, `18` rules)
- **By Severity:** `CRITICAL`: **1,227** | `HIGH`: **1,310** | `MEDIUM`: **1,023**
- **By Rule:**
  - `VAL-002` (Duplicate Employee ID): **800** (400 duplicate pairs)
  - `VAL-004` (Invalid Email Format): **132**
  - `VAL-005` (Invalid Employment Status): **147**
  - `VAL-008` (Missing Salary): **163**
  - `VAL-009` (Negative Salary): **149**
  - `VAL-010` (Invalid Assignment Status): **214**
  - `VAL-011` (Missing Primary Assignment): **1,000** (includes 200 missing-primary anomalies + records in Source B without primary assignment or inactive status interactions)
  - `VAL-013` (Terminated With Active Assignment): **278** (triggered where Source B status is `TERMINATED` while its assignment remains `ACTIVE`)
  - `VAL-014` (Invalid Assignment Dates): **181**
  - `VAL-015` (Invalid Manager Hierarchy): **214**
  - `VAL-018` (Compensation Outlier MAD): **282**

### Reconciliation Findings (`20,354` comparisons)
- **Matched:** **16,283** | **Mismatched:** **3,321** | **Missing in A:** **267** | **Missing in B:** **83** | **Duplicate:** **400**
- **By Mismatch Type:** `SALARY_MISMATCH`: **1,512** | `FIELD_MISMATCH`: **1,409** | `STATUS_MISMATCH`: **747** | `DUPLICATE_RECORD`: **400** | `DATE_MISMATCH`: **191** | `MISSING_IN_SOURCE_A`: **267** | `MISSING_IN_SOURCE_B`: **83**
- **Quality Scores:** Overall **93.5%** (Completeness **99.9%**, Validity **97.0%**, Uniqueness **97.0%**, Consistency **80.0%**)

### AI Investigation Results
- **3** representative `AIInvestigation` records created from real detected `SALARY_MISMATCH`, `STATUS_MISMATCH`, and `VAL-002` findings using deterministic evidence analysis.

---

## 6. Performance Benchmarks & Database Environment

- **Environment:** Windows, Python 3.12+, SQLite (isolated temporary file). *Note: SQLite single-writer lock timings are not representative of PostgreSQL production throughput.*
- **Measured Timings (20,000 logical employees / 39,800 Employee rows + 39,400 Assignment rows):**
  - Source payload generation: **3.419s**
  - Connector normalization: **0.579s**
  - Bulk database ingestion: **61.399s**
  - Validation scan (18 rules, 39,800 records): **16.158s**
  - Identity matching & reconciliation: **20.175s**
  - Peak traced Python memory (`tracemalloc`): **320.84 MB**

---

## 7. Test & Validation Results

- Added `backend/apps/employees/tests_enterprise_demo.py` (3 comprehensive deterministic tests at 100/200-employee scale).
- `ruff check .`: Passed (`All checks passed!`)
- `ruff format --check .`: Passed (`95 files already formatted`)
- `python manage.py check`: Passed (`0 silenced`)
- `python manage.py makemigrations --check --dry-run`: Passed (`No changes detected`)
- `python -m coverage run manage.py test`: Passed (**136 tests**: 135 passed, 1 skipped)
- `python -m coverage report --fail-under=85`: Passed (**94%** overall coverage)

---

## 8. Known Limitations

- Benchmarks were measured on local SQLite rather than PostgreSQL; production PostgreSQL `bulk_create`/`bulk_update` timings will differ.
- Source A and Source B payloads are generated in-memory in `generate_source_payloads()` (~320.84 MB peak traced memory at 20,000 employees); scaling to 500k+ employees would require generator-yielded chunk streaming.
- Email-casing differences (`First.Last` vs `first.last`) are intentionally normalized by reconciliation and therefore do not emit false-positive `FIELD_MISMATCH` rows.
