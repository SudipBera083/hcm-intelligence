# Day 13.2 — Advanced Lifecycle, Assignment & Compensation Validation Engine Report

**Date:** 2026-11-27  
**Baseline:** `main` (`c475350`, GitHub Actions Backend CI, Frontend CI, and PostgreSQL 16 + Redis 7 + Celery Worker/Beat CI passing)  
**Final Status:** **`READY FOR REVIEW`** (uncommitted and unpushed)

---

## 1. Architecture Changes

### 1.1 Extensible Rule-Handler Registry (`backend/apps/quality/services/validation_engine.py`)
- Replaced the monolithic `if/elif` loop with a decorator-driven `RULE_REGISTRY` (`@register_rule("VAL-XXX")`) and `_resolve_handler(rule)`.
- Introduced `ValidationContext` dataclass holding preloaded, organization-scoped datasets (`employees`, `assignments_by_emp`, `dup_counts`, `org_employees_by_number`, `dept_dominant_currency`, `org_dominant_currency`, `dept_salary_stats`, `org_salary_stats`, `as_of_date`).
- Preserved `VAL-001`..`VAL-010`, generic `rule_type="required"` fallback, `ValidationRule`/`ValidationResult` schema (no migrations required), `AuditLog` tracking, and API compatibility.

### 1.2 Mock Assignment Extraction (`backend/apps/integrations/connectors.py`)
- Extended `MockHRISConnector.extract_records()` to support `config_json["mock_assignments"]` alongside `config_json["mock_employees"]`, preserving `mode="no-op"` when neither payload is present.
- Added `manager_employee_number` persistence in `ingest_extracted_records()` so ingested assignments retain manager hierarchy references.

---

## 2. Rule Catalogue & Business Semantics

| Rule Code | Name / Purpose | Key Semantics |
|---|---|---|
| `VAL-001`..`VAL-010` | Core completeness, format, enum, date & status checks | Preserved identically |
| `VAL-011` | Active employee missing primary assignment | Only applies to `ACTIVE` employees; requires >= 1 `is_primary=True`, `assignment_status="ACTIVE"`, effective as of `as_of_date` |
| `VAL-012` | Multiple overlapping active primary assignments | Pairwise `_ranges_overlap()` across `is_primary=True` + `ACTIVE` assignments; sequential non-overlapping history is valid |
| `VAL-013` | Terminated employee holding `ACTIVE` assignment | Only flags `ACTIVE` assignments that are currently effective (`effective_end_date >= as_of_date` or `None`) |
| `VAL-014` | Invalid assignment effective dates | Flags `effective_end_date < effective_start_date` and `effective_start_date < employee.hire_date` |
| `VAL-015` | Broken or self-referential manager hierarchy | Evaluates currently effective `ACTIVE` assignments; uses **org-wide** `org_employees_by_number` across all org sources so legitimate cross-source managers are not flagged; flags self-reference, missing org manager, or all-`TERMINATED` manager |
| `VAL-016` | Active employee zero salary or missing currency | Flags `ACTIVE` employees with `salary_amount == 0` or missing `salary_currency` when `salary_amount` is set |
| `VAL-017` | Compensation currency inconsistency | Compares `salary_currency` against `expected_currency` or clear department/org dominant currency (skips ties) |
| `VAL-018` | Statistical compensation outlier | Requires `count >= min_sample_size` (default `5`) and `stdev > 0`; flags `|z| >= z_threshold` (default `2.5`) as a **review-recommended anomaly** rather than a confirmed error |

---

## 3. Database & Query Performance Considerations

- **No migrations required:** All new rules operate on existing `Employee` and `Assignment` columns (`is_primary`, `effective_start_date`, `effective_end_date`, `manager_employee_number`, `salary_amount`, `salary_currency`).
- **O(1) per-employee lookups:** `org_employees_by_number`, `assignments_by_emp`, `dept_dominant_currency`, and `dept_salary_stats` are precomputed once per `run_validation_scan()` call (avoiding N+1 queries).
- **Batched writes:** `ValidationResult.objects.bulk_create(ctx.results, batch_size=1000)`.

---

## 4. Test Results

Added `backend/apps/quality/tests_advanced_validation.py` (8 comprehensive tests covering `VAL-011`..`VAL-018`, effective dates, historical assignments, overlapping vs sequential primary assignments, cross-source manager lookup + org isolation, small-sample/zero-variance statistical safety, and `MockHRISConnector` assignment ingestion + idempotent re-sync).

| Check | Result | Notes |
|---|---|---|
| `python manage.py check` | `System check identified no issues (0 silenced).` | Clean |
| `python manage.py makemigrations --check --dry-run` | `No changes detected` | No schema changes |
| `python manage.py test` (Local SQLite) | `Ran 79 tests in 23.267s — OK (skipped=1)` | `CeleryRedisBrokerIntegrationTests` skipped locally (Redis offline) |
| `npm test -- --run` (`frontend`) | `1 passed (1)` | `src/App.test.tsx` |
| `npm run build` (`frontend`) | `✓ built in 580ms` | `tsc && vite build` |

---

## 5. Known Limitations

- Cloud PostgreSQL 16 + Redis 7 CI run for Day 13.2 has not yet been triggered (changes are uncommitted/unpushed).
- `run_validation_scan()` continues to materialize scoped `employees` and `org_employees` lists in memory; chunked partitioning remains planned for >250K scale.

---

**FINAL STATUS: `READY FOR REVIEW`**
