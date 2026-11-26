# Day 12.10 — Employee Sync Failure Analysis
## `verify_cloud_infrastructure.py` — `MOCK_HRIS` Zero-Employee Extraction

**Date:** 2026-11-27  
**Failing Location:** `backend/scripts/verify_cloud_infrastructure.py`  
**Failing Assertion:** `assert Employee.objects.filter(organization=org_a, data_source=ds_a).count() >= 1`  
**Final Status:** **`READY FOR CI RERUN`**

---

## 1. Root Cause

1. `MockHRISConnector` (`backend/apps/integrations/connectors.py:62-72`) only implemented `test_connection()` and **did not override `extract_records()`**.
2. Consequently, when `task_sync_data_source` called `get_connector(DataSource.SourceType.MOCK_HRIS).extract_records(data_source)`, it fell back to `BaseConnector.extract_records()`, which returned:
   ```python
   ExtractionResult(success=True, mode="no-op")  # employees=[], assignments=[]
   ```
3. `_run_sync_for_source()` (`backend/apps/integrations/tasks.py`) saw `extraction.employees == []`, skipped `ingest_extracted_records()`, and returned `status: "SUCCESS"` with `records_extracted: 0`, `records_created: 0`.
4. Additionally, `verify_cloud_infrastructure.py` created `ds_a` and `ds_b` with `source_type=DataSource.SourceType.MOCK_HRIS` without any synthetic `mock_employees` payload in `config_json`.

---

## 2. Exact Files & Functions Involved

- `backend/apps/integrations/connectors.py`:
  - `BaseConnector.extract_records()`
  - `MockHRISConnector.extract_records()` (added)
  - `ingest_extracted_records()`
- `backend/apps/integrations/tasks.py`:
  - `_run_sync_for_source()`
  - `task_sync_data_source()`
- `backend/scripts/verify_cloud_infrastructure.py`:
  - `ds_a` / `ds_b` creation and Step 4 assertions
- `backend/apps/integrations/tests_celery.py`:
  - `CeleryTaskVerificationTests.test_mock_hris_with_synthetic_payload_syncs_employees` (added)

---

## 3. Exact Fix Implemented

1. **`MockHRISConnector.extract_records()` (`backend/apps/integrations/connectors.py`):**
   - Reads `data_source.config_json.get("mock_employees")`.
   - When absent, preserves backwards-compatible `ExtractionResult(success=True, mode="no-op")`.
   - When present, normalizes each synthetic employee record (`external_record_id`, `employee_number`, `first_name`, `last_name`, `full_name`, `email`, `employment_status`, `hire_date`, `effective_date`, `department`, `salary_amount`, `salary_currency`) and returns `ExtractionResult(success=True, employees=normalized, assignments=[], pages_fetched=1, mode="mock_hris")`.
2. **`backend/scripts/verify_cloud_infrastructure.py`:**
   - Configures deterministic synthetic `mock_employees` in `ds_a.config_json` and `ds_b.config_json` (without any direct `Employee.objects.create()` shortcut).
   - Verifies `finished.result_json["records_extracted"] >= 1`, `finished.result_json["records_created"] >= 1`, `Employee.objects.filter(organization=org_a, data_source=ds_a).count() >= 1`, and cross-org isolation (`Employee.objects.filter(organization=org_b, data_source=ds_a).count() == 0`).
3. **`backend/apps/integrations/tests_celery.py`:**
   - Added `test_mock_hris_with_synthetic_payload_syncs_employees` verifying the full `task_sync_data_source` -> `MockHRISConnector` -> `ingest_extracted_records` path.

---

## 4. Before / After Results

| Check | Before Fix | After Fix |
|---|---|---|
| `task_sync_data_source` (`MOCK_HRIS`) | `records_extracted=0, records_created=0` | `records_extracted >= 1, records_created >= 1` (verified locally via `test_mock_hris_with_synthetic_payload_syncs_employees`) |
| `Employee.objects.filter(organization=org_a, data_source=ds_a).count()` | `0` (failed in CI) | `1` (verified locally; PostgreSQL + real Celery worker rerun pending push) |
| `python manage.py check` | `0 issues` | `0 issues` |
| `python manage.py makemigrations --check --dry-run` | `No changes detected` | `No changes detected` |
| `python manage.py test` (Local SQLite) | `70 tests` | **`Ran 71 tests in 22.709s — OK (skipped=1)`** (`CeleryRedisBrokerIntegrationTests` skipped locally) |
| `npm test -- --run` & `npm run build` | `1 passed`, `528ms` | **`1 passed`**, **`✓ built in 504ms`** |

---

## 5. Remaining Limitations

- Live execution of `verify_cloud_infrastructure.py` against **PostgreSQL 16 + Redis 7 + 2 Celery Workers + Celery Beat** remains pending push and rerun on GitHub Actions.

---

**FINAL STATUS: `READY FOR CI RERUN`**
