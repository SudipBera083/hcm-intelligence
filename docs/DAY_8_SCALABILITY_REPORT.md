# Day 8 — Enterprise Load Testing & Scalability Report

**Project:** HCM Intelligence (`v0.5.0` + Day 6–8 uncommitted improvements)  
**Date:** 2026-11-27  
**Benchmark Script:** `backend/scripts/benchmark_scalability.py`  
**Generator Command:** `backend/apps/employees/management/commands/generate_synthetic_data.py`

---

## 1. Environment Details

- **OS / Runtime:** Windows, Python `3.15.2`, Django `6.1.3`, DRF `3.18.3`
- **Database Engine Tested:** SQLite (`django.db.backends.sqlite3`, `backend/db.sqlite3`)
- **Important Caveat:** All measurements below were executed on local **SQLite** in a single-process test harness (`APIClient` + `CaptureQueriesContext` + `tracemalloc`). SQLite results **do not** represent PostgreSQL multi-worker concurrency or MVCC performance.
- **Load-Testing Tools:** `locust` and `k6` were not installed in this environment. Sequential API latency/percentile measurements (`15` iterations per endpoint per scale tier) were collected via `benchmark_scalability.py`.

---

## 2. Synthetic Dataset Generation Instructions

```powershell
# Generate 10,000 synthetic employees across 5 organizations (deterministic seed=42)
cd backend
.\.venv\Scripts\python.exe manage.py generate_synthetic_data --employees 10000 --organizations 5 --seed 42

# Safely remove ONLY synthetic load-test organizations (industry="SYNTHETIC_LOAD_TEST", slug^="synth-org-")
.\.venv\Scripts\python.exe manage.py generate_synthetic_data --cleanup
```

- **Isolation Guarantee:** Non-synthetic organizations (e.g., `acme-hr-tech`) are never modified or deleted by `--cleanup`.

---

## 3. Dataset Sizes Actually Tested

All four target tiers were generated, benchmarked, and cleaned up:
1. **1,000 employees** across 5 organizations (200 in Org 1) — generated in `1.70s`
2. **10,000 employees** across 5 organizations (2,000 in Org 1) — generated in `3.97s`
3. **50,000 employees** across 5 organizations (10,000 in Org 1) — generated in `13.37s`
4. **100,000 employees** across 5 organizations (20,000 in Org 1) — generated in `29.89s`

---

## 4. API Performance Results (Org 1 Slice, 15 Iterations/Endpoint, 0% Error Rate)

| Endpoint | 1K (200/org) Avg / p95 | 10K (2K/org) Avg / p95 | 50K (10K/org) Avg / p95 | 100K (20K/org) Avg / p95 | Queries |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `dashboard-summary` | `22.69` / `17.17` ms | `13.01` / `16.79` ms | `19.25` / `21.98` ms | `32.16` / `36.04` ms | `16` |
| `employees-list` | `7.93` / `9.83` ms | `17.38` / `18.48` ms | `69.25` / `73.96` ms | `137.50` / `147.15` ms | `2` |
| `employees-detail` | `6.60` / `7.67` ms | `5.99` / `7.14` ms | `6.66` / `7.65` ms | `4.87` / `5.88` ms | `4` |
| `data-sources` | `4.61` / `5.82` ms | `6.01` / `7.59` ms | `25.81` / `27.31` ms | `42.09` / `43.23` ms | `3` |
| `validation-results` | `5.31` / `6.71` ms | `7.25` / `10.99` ms | `5.61` / `6.63` ms | `7.34` / `8.45` ms | `2` |
| `reconciliation-results` | `5.10` / `6.52` ms | `3.53` / `3.88` ms | `3.42` / `3.53` ms | `3.12` / `3.42` ms | `2` |
| `executive-analytics` | `16.41` / `19.93` ms | `17.02` / `18.25` ms | `28.63` / `32.91` ms | `41.60` / `43.66` ms | `27` |
| `monitoring-summary` | `5.08` / `6.07` ms | `4.95` / `5.73` ms | `4.41` / `4.85` ms | `4.08` / `4.22` ms | `10` |
| `background-tasks` | `2.42` / `3.01` ms | `2.85` / `3.48` ms | `1.58` / `1.95` ms | `1.68` / `2.10` ms | `1` |

---

## 5. Database Query & `EXPLAIN QUERY PLAN` Benchmarks

- **`EXPLAIN QUERY PLAN` (`Employee` filtered by `organization_id, employment_status`):**
  `SEARCH employees_employee USING INDEX employees_e_organiz_144578_idx (organization_id=? AND employment_status=?)` — index scan confirmed (no full table scan).
- **Employee List Pagination:** Constant `2` queries across all scale tiers, but latency rises from `7.93 ms` (200/org) to `137.50 ms` (20k/org) due to `Count("validation_results")` join + `OFFSET` pagination.

---

## 6. Validation, Reconciliation, Analytics & Export Benchmarks

| Operation (Org 1 Slice) | 1K (200/org) | 10K (2K/org) | 50K (10K/org) | 100K (20K/org) |
| :--- | :--- | :--- | :--- | :--- |
| **Validation Scan** | `69.26 ms` (8q, 0.99 MB) | `528.81 ms` (8q, 9.21 MB) | `2,728.82 ms` (8q, 47.36 MB) | `6,215.25 ms` (10q, 93.69 MB) |
| **Reconciliation** | `260.87 ms` (26q, 2.66 MB) | `2,500.02 ms` (31q, 18.09 MB) | `12,711.96 ms` (55q, 72.30 MB) | `24,937.77 ms` (85q, 142.09 MB) |
| **Quality Score** | `13.84 ms` (5q, 0.04 MB) | `14.23 ms` (5q, 0.04 MB) | `27.07 ms` (5q, 0.04 MB) | `46.75 ms` (5q, 0.04 MB) |
| **Exec Analytics** | `83.83 ms` (27q, 1.06 MB) | `493.52 ms` (27q, 10.15 MB) | `2,530.54 ms` (27q, 50.73 MB) | `5,278.62 ms` (27q, 101.07 MB) |
| **CSV Export (Employees)** | `55.16 ms` (2q, 0.55 MB) | `334.88 ms` (2q, 3.70 MB) | `1,706.26 ms` (2q, 5.06 MB) | `3,414.18 ms` (2q, 7.58 MB) |
| **PDF Export (Exec Qual)** | `29.53 ms` (8q, 0.57 MB) | `30.78 ms` (8q, 0.47 MB) | `46.06 ms` (8q, 0.47 MB) | `65.62 ms` (8q, 0.47 MB) |

---

## 7. Identified Bottlenecks & Optimizations Applied (Before / After)

1. **`sync_drift_from_reconciliation()` N+1 Query Storm (FIXED)**:
   - *Before (10K tier):* `4,170` queries (`7,474.17 ms`) due to per-mismatch `filter().first()` + `.save()`.
   - *After (10K tier):* `31` queries (`2,500.02 ms`) via preloaded dict + `bulk_create`/`bulk_update(..., batch_size=1000)` — **134x fewer queries, 3x faster**.
2. **`check_redis_health()` Blocking TCP Timeout on Monitoring API (FIXED)**:
   - *Before:* `2,027.57 ms` per `/api/v1/monitoring/summary/` request when Redis was offline in eager mode.
   - *After:* `4.08 ms` (**497x faster**) by skipping blocking TCP `ping()` when `CELERY_TASK_ALWAYS_EAGER=True`.
3. **O(N²) Unmatched Field Matching in `identity_resolution.py` (FIXED)**:
   - Replaced nested loop with hash-indexed `b_field_index` (`O(N)`).
4. **SQLite `too many SQL variables` Risk in `bulk_create` (FIXED)**:
   - Added `batch_size=1000` to `ValidationResult`, `ReconciliationResult`, and `EmployeeMatch` `bulk_create()` calls.

---

## 8. Remaining Bottlenecks & Frontend Chart Analysis

- **`Employee` List `Count("validation_results")` & `OFFSET` Pagination:** `137.50 ms` at 20k/org; keyset (cursor) pagination and denormalized issue counts are recommended above 50k/org.
- **`run_reconciliation` & `run_validation_scan` Memory:** At 20k/org, `run_reconciliation` peaked at `142.09 MB` and `24.9s` — **must** always run asynchronously via Celery in production (never in HTTP request handlers).
- **`BarChart` Frontend Chunk (`417.77 kB` / `118.65 kB` gzip):** Caused by `recharts` + D3 internals. Because `DashboardPage` and `ExecutiveAnalyticsPage` are lazy-loaded via `React.lazy()`, users on `LoginPage`, `EmployeesPage`, or `DataSourcesPage` do not download this chunk. Replacing `recharts` was deferred to preserve chart fidelity.

---

## 9. PostgreSQL Readiness Checklist

- **Compatibility:** All models use standard Django fields (`UUIDField`, `JSONField`, `DecimalField`) and `TruncDate` (compatible with PostgreSQL). No raw SQLite-only SQL exists in application code.
- **Recommended PostgreSQL Indexes (Not Required on SQLite):**
  - GIN index on `Employee.raw_payload_json` if JSON querying is added later.
  - Partial index on `ValidationResult(organization_id, employee_id) WHERE status = 'OPEN'` for faster `EmployeeViewSet` issue counting.
- **Concurrency:** SQLite serializes writes (`database is locked` under concurrent Celery workers); PostgreSQL (`DB_ENGINE=postgresql`) is **mandatory** before enabling concurrent Celery workers.

---

## 10. Status Matrix

- **Tested Successfully:** Synthetic data generation (1k–100k), API latency/query counts (1k–100k), SQL quality scoring (0.04 MB peak at 100k), CSV streaming (`7.58 MB` peak at 100k), PDF generation (`65.62 ms` at 100k), `EXPLAIN QUERY PLAN` index usage.
- **Tested with Limitations:** Single-process SQLite only (no concurrent multi-user Locust/k6 run; `locust` and `k6` not installed).
- **Not Tested:** PostgreSQL performance, distributed Redis + Celery Beat concurrency, 100k+ records inside a single organization.
