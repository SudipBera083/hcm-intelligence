# Day 13.2.36 — PostgreSQL NUL Byte Compatibility Fix

## 1. Confirmed Root Cause

- **Failed Workflow:** `Infrastructure Integration (PostgreSQL + Redis + Celery)` on commit `8f65ad56465ffc537879cc71a8a1934ba1b0ed25` (Step 7: `Run full Django test suite against PostgreSQL and Redis`).
- **Failing Tests:**
  1. `apps.quality.tests_export_security.CSVExportSecurityTests.test_all_four_csv_exports_sanitize_formulas_and_preserve_negative_salary`
  2. `apps.quality.tests_export_security.CSVExportSecurityTests.test_sanitize_csv_cell_neutralizes_formulas_and_preserves_numbers_and_text`
- **Exception:** `django.db.utils.DataError: PostgreSQL text fields cannot contain NUL (0x00) bytes`
- **Exact Affected Fixture:** `backend/apps/quality/tests_export_security.py` in `CSVExportSecurityTests.setUp()`, where `IntegrationExecution.objects.create(..., error_message='  \x00=IMPORTXML("http://evil.test")')` attempted to insert a NUL (`0x00`) byte into `IntegrationExecution.error_message` (`models.TextField`). SQLite accepts NUL bytes in `TEXT` columns, whereas PostgreSQL 16 rejects them.

---

## 2. Files Modified

- `backend/apps/quality/tests_export_security.py`
- `docs/DAY_13_2_36_POSTGRESQL_COMPATIBILITY_FIX.md`

---

## 3. Changes to Security Tests & Regression Coverage

- **PostgreSQL-Compatible Fixture (`CSVExportSecurityTests.setUp()`):**
  - Replaced `'  \x00=IMPORTXML("http://evil.test")'` with `'  \x0b=IMPORTXML("http://evil.test")'` on `IntegrationExecution.error_message`, and updated the `executions` export assertion in `test_all_four_csv_exports_sanitize_formulas_and_preserve_negative_salary` to expect `"'  \x0b=IMPORTXML"`.
  - This preserves leading-whitespace + ASCII control character (`0x0B`) formula-trigger testing through the full database-to-CSV export pipeline without inserting `0x00` into PostgreSQL `TEXT`.
  - All four CSV export endpoints (`employees`, `validations`, `reconciliations`, `executions`), `=CMD()`, `+evil`, `-cmd`, `@SUM`, and negative salary preservation (`-5000.00`) remain intact.
- **In-Memory NUL-Byte Regression Test Added:**
  - Added `CSVExportSecurityTests.test_nul_byte_csv_formula_neutralization_at_export_boundary`, exercising `_write_sanitized_row` + `csv.writer`/`csv.reader` directly in memory on `'  \x00=IMPORTXML("http://evil.test")'`, `"\x00+1"`, and `"Safe status"` without writing NUL bytes to the database.
  - Existing unit assertions in `test_sanitize_csv_cell_neutralizes_formulas_and_preserves_numbers_and_text` (including `sanitize_csv_cell("\x00+1") == "'\x00+1"`) are preserved unchanged.

---

## 4. Verification Results

### SQLite Test & Quality Gate Results (Local)
- `python manage.py test apps.quality.tests_export_security`: `Ran 3 tests in 1.130s, OK`
- `python -m coverage run manage.py test`: `Ran 153 tests in 39.486s, OK (skipped=1)`
- `python -m coverage report --fail-under=85`: `95%` (`3825` stmts, `208` miss; `apps/quality/services/export_service.py` `100%`)
- `ruff check .`: `All checks passed!`
- `ruff format --check .`: `101 files already formatted`
- `python manage.py check`: `System check identified no issues (0 silenced).`
- `python manage.py makemigrations --check --dry-run`: `No changes detected`
- Safety env preserved: `ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY` disabled.

### PostgreSQL Test Results
- **Not verified locally:** `docker` CLI (`29.9.3`) is present, but the local Docker Desktop daemon (`dockerDesktopLinuxEngine`) is not running, so PostgreSQL 16 and Redis 7 containers could not be started locally. PostgreSQL compatibility must be confirmed by running the `Infrastructure Integration` GitHub Actions workflow after committing and pushing this fix.

---

## 5. Remaining Limitations

1. Local PostgreSQL 16 + Redis 7 verification could not run because the local Docker daemon is unavailable.
2. Changes remain uncommitted in the working tree for user review (`git add .` / auto-commit / auto-push were not executed).
