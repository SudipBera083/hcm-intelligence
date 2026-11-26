"""
Reproducible Scalability & Performance Benchmark Suite (Day 8).

Measures:
- Synthetic data generation time (1k, 10k, 50k, 100k employees)
- API endpoint query counts (CaptureQueriesContext) & latencies
- Engine latencies, query counts, and peak memory (tracemalloc)
- CSV and PDF export latencies & memory
- SQLite EXPLAIN QUERY PLAN for core employee queries
"""

import os
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.conf import settings

if "testserver" not in settings.ALLOWED_HOSTS:
    settings.ALLOWED_HOSTS.append("testserver")

from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

from apps.accounts.models import Organization, User
from apps.employees.models import Employee
from apps.integrations.models import DataSource
from apps.quality.pdf_reports import build_pdf_report
from apps.quality.services.analytics_engine import get_executive_analytics
from apps.quality.services.reconciliation_engine import run_reconciliation
from apps.quality.services.scoring_engine import calculate_quality_scores
from apps.quality.services.validation_engine import run_validation_scan


def measure_fn(fn):
    tracemalloc.start()
    t0 = time.perf_counter()
    with CaptureQueriesContext(connection) as ctx:
        res = fn()
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "result": res,
        "duration_ms": elapsed_ms,
        "queries": len(ctx),
        "peak_mb": round(peak_bytes / (1024 * 1024), 2),
    }


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(len(sorted_vals) * p) - 1))
    return round(sorted_vals[idx], 2)


def benchmark_api_endpoints(org, user, iterations: int = 15):
    client = APIClient()
    client.force_authenticate(user=user)
    first_emp = Employee.objects.filter(organization=org).first()
    endpoints = [
        ("dashboard-summary", "/api/v1/dashboard/summary/"),
        ("employees-list", "/api/v1/employees/"),
        ("employees-detail", f"/api/v1/employees/{first_emp.id}/"),
        ("data-sources", "/api/v1/data-sources/"),
        ("validation-results", "/api/v1/validation-results/"),
        ("reconciliation-results", "/api/v1/reconciliation-results/"),
        ("executive-analytics", "/api/v1/analytics/executive/"),
        ("monitoring-summary", "/api/v1/monitoring/summary/"),
        ("background-tasks", "/api/v1/tasks/"),
    ]

    results = {}
    for name, url in endpoints:
        latencies = []
        errors = 0
        query_count = 0
        for i in range(iterations):
            t0 = time.perf_counter()
            if i == 0:
                with CaptureQueriesContext(connection) as ctx:
                    resp = client.get(url)
                query_count = len(ctx)
            else:
                resp = client.get(url)
            latencies.append((time.perf_counter() - t0) * 1000)
            if resp.status_code >= 400:
                errors += 1
        latencies.sort()
        avg_ms = round(statistics.mean(latencies), 2)
        results[name] = {
            "avg_ms": avg_ms,
            "median_ms": round(statistics.median(latencies), 2),
            "p95_ms": percentile(latencies, 0.95),
            "p99_ms": percentile(latencies, 0.99),
            "rps_seq": round(1000.0 / avg_ms, 1) if avg_ms > 0 else 0,
            "queries": query_count,
            "errors": errors,
        }
    return results


def run_scale_suite(total_employees: int, num_orgs: int = 5, seed: int = 42):
    print(f"\n=== BENCHMARKING {total_employees:,} EMPLOYEES ({num_orgs} ORGS) ===")
    t0 = time.perf_counter()
    call_command(
        "generate_synthetic_data",
        employees=total_employees,
        organizations=num_orgs,
        seed=seed,
        verbosity=0,
    )
    gen_sec = round(time.perf_counter() - t0, 2)
    print(f"Generation time: {gen_sec}s")

    org = Organization.objects.get(slug=f"synth-org-{seed}-1")
    user = User.objects.get(username=f"synth_admin_{seed}_1")
    src_a = DataSource.objects.get(organization=org, name="Synth Workday HRIS")
    src_b = DataSource.objects.get(organization=org, name="Synth BambooHR")
    org_emp_count = Employee.objects.filter(organization=org).count()
    print(f"Org 1 employee count: {org_emp_count:,}")

    api_res = benchmark_api_endpoints(org, user, iterations=15)
    for ep, m in api_res.items():
        print(
            f"  API {ep:22s}: avg={m['avg_ms']:6.2f}ms med={m['median_ms']:6.2f}ms "
            f"p95={m['p95_ms']:6.2f}ms q={m['queries']:2d} err={m['errors']}"
        )

    val_m = measure_fn(lambda: run_validation_scan(org, actor=user))
    rec_m = measure_fn(lambda: run_reconciliation(org, src_a, src_b, actor=user))
    sco_m = measure_fn(lambda: calculate_quality_scores(org))
    ana_m = measure_fn(lambda: get_executive_analytics(org))
    pdf_m = measure_fn(lambda: build_pdf_report(org, "executive-quality"))

    client = APIClient()
    client.force_authenticate(user=user)
    csv_m = measure_fn(lambda: client.get("/api/v1/reports/export/employees/"))

    print(
        f"  Engine validation_scan  : {val_m['duration_ms']}ms | q={val_m['queries']} | peak={val_m['peak_mb']}MB | failures={val_m['result']['failures_found']}"
    )
    print(
        f"  Engine reconciliation   : {rec_m['duration_ms']}ms | q={rec_m['queries']} | peak={rec_m['peak_mb']}MB | compared={rec_m['result'].total_compared}"
    )
    print(
        f"  Engine quality_scores   : {sco_m['duration_ms']}ms | q={sco_m['queries']} | peak={sco_m['peak_mb']}MB"
    )
    print(
        f"  Engine exec_analytics   : {ana_m['duration_ms']}ms | q={ana_m['queries']} | peak={ana_m['peak_mb']}MB"
    )
    print(
        f"  Export CSV (employees)  : {csv_m['duration_ms']}ms | q={csv_m['queries']} | peak={csv_m['peak_mb']}MB"
    )
    print(
        f"  Export PDF (exec-qual)  : {pdf_m['duration_ms']}ms | q={pdf_m['queries']} | peak={pdf_m['peak_mb']}MB"
    )

    with connection.cursor() as cur:
        cur.execute(
            "EXPLAIN QUERY PLAN SELECT id, employee_number FROM employees_employee WHERE organization_id = %s AND employment_status = %s",
            [str(org.id).replace("-", ""), "ACTIVE"],
        )
        print("  EXPLAIN QUERY PLAN (emp filter):", cur.fetchall())


if __name__ == "__main__":
    try:
        for size in (1000, 10000, 50000, 100000):
            run_scale_suite(size, num_orgs=5, seed=42)
            call_command("generate_synthetic_data", cleanup=True, verbosity=0)
    finally:
        call_command("generate_synthetic_data", cleanup=True, verbosity=0)
