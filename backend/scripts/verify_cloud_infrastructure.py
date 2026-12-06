"""
Cloud Infrastructure Integration Verification Script (Day 12).

Executes against live PostgreSQL 16, live Redis 7, 2 live Celery worker processes,
and a live Celery Beat scheduler on GitHub Actions hosted runners.

Strict safety rules:
- ORACLE_HCM_ALLOW_LIVE must remain False
- GEMINI_API_KEY is not used / external calls remain mocked or synthetic
- Never logs credentials or connection URLs
- Cleans up all synthetic test records in finally block
"""

import concurrent.futures
import os
import sys
import threading
import time
import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

import redis
from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, connection
from django.utils import timezone

from apps.accounts.models import Organization
from apps.employees.models import Employee
from apps.integrations.models import AuditLog, BackgroundTaskRun, DataSource, SyncSchedule
from apps.integrations.tasks import (
    WORKER_HEALTH_CACHE_KEY,
    InvalidTaskConfigurationError,
    check_celery_workers_health,
    check_redis_health,
    classify_task_exception,
    dispatch_background_task,
    task_sync_data_source,
)


def poll_task_completion(task_run_id, timeout_seconds: int = 30) -> BackgroundTaskRun:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        run = BackgroundTaskRun.objects.get(id=task_run_id)
        if run.status in (
            BackgroundTaskRun.Status.COMPLETED,
            BackgroundTaskRun.Status.FAILED,
        ):
            return run
        time.sleep(0.5)
    raise TimeoutError(f"BackgroundTaskRun {task_run_id} did not finish within {timeout_seconds}s")


def main() -> None:
    assert connection.vendor == "postgresql", f"Expected postgresql, got {connection.vendor}"
    assert not getattr(settings, "CELERY_TASK_ALWAYS_EAGER", True), (
        "Expected CELERY_TASK_ALWAYS_EAGER=False"
    )
    assert os.getenv("ORACLE_HCM_ALLOW_LIVE", "false").lower() == "false", (
        "ORACLE_HCM_ALLOW_LIVE must be false"
    )

    suffix = uuid.uuid4().hex[:8]
    org_a = None
    org_b = None

    try:
        # ------------------------------------------------------------------
        # 1. Redis Connectivity & Broker Failure Behavior
        # ------------------------------------------------------------------
        client = redis.Redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=2)
        assert client.ping() is True, "Redis PING failed"
        redis_health = check_redis_health()
        assert redis_health["available"] is True and redis_health["eager_mode"] is False
        print("[PASS] 1. Redis live PING and check_redis_health()")

        # Safe degraded behavior when broker is unreachable (no credential leakage)
        with patch.object(
            settings, "CELERY_BROKER_URL", "redis://:ci_secret_token@127.0.0.1:6399/0"
        ):
            degraded = check_redis_health()
            assert degraded["available"] is False
            assert "ci_secret_token" not in degraded.get("error", "")
        print("[PASS] 2. Redis broker failure degrades safely without credential leakage")

        # ------------------------------------------------------------------
        # 2. Live Celery Worker Inspection
        # ------------------------------------------------------------------
        cache.delete(WORKER_HEALTH_CACHE_KEY)
        worker_health = check_celery_workers_health(timeout=2.0)
        assert worker_health["verified"] is True, f"Worker health not verified: {worker_health}"
        assert worker_health["available"] is True, f"No active workers: {worker_health}"
        assert worker_health["active_workers"] >= 1, f"Expected >=1 worker, got {worker_health}"
        print(
            f"[PASS] 3. Live Celery worker ping: active_workers={worker_health['active_workers']}"
        )

        # ------------------------------------------------------------------
        # 3. Synthetic Orgs & Sources Setup
        # ------------------------------------------------------------------
        org_a = Organization.objects.create(
            name=f"Cloud Org A {suffix}", slug=f"cloud-org-a-{suffix}"
        )
        org_b = Organization.objects.create(
            name=f"Cloud Org B {suffix}", slug=f"cloud-org-b-{suffix}"
        )
        ds_a = DataSource.objects.create(
            organization=org_a,
            name=f"Cloud Mock HRIS A {suffix}",
            source_type=DataSource.SourceType.MOCK_HRIS,
            config_json={
                "mock_employees": [
                    {
                        "external_record_id": f"CLOUD-EXT-A-{suffix}",
                        "employee_number": f"CLOUD-EMP-A-{suffix}",
                        "first_name": "Alice",
                        "last_name": "Cloud",
                        "full_name": "Alice Cloud",
                        "email": f"alice.cloud.{suffix}@example.com",
                        "employment_status": "ACTIVE",
                        "hire_date": "2024-01-15",
                        "effective_date": "2024-01-15",
                        "department": "Engineering",
                        "salary_amount": "125000.00",
                        "salary_currency": "USD",
                    }
                ]
            },
        )
        ds_b = DataSource.objects.create(
            organization=org_b,
            name=f"Cloud Mock HRIS B {suffix}",
            source_type=DataSource.SourceType.MOCK_HRIS,
            config_json={
                "mock_employees": [
                    {
                        "external_record_id": f"CLOUD-EXT-B-{suffix}",
                        "employee_number": f"CLOUD-EMP-B-{suffix}",
                        "first_name": "Bob",
                        "last_name": "Cloud",
                        "full_name": "Bob Cloud",
                        "email": f"bob.cloud.{suffix}@example.com",
                        "employment_status": "ACTIVE",
                        "hire_date": "2024-02-01",
                        "effective_date": "2024-02-01",
                        "department": "Finance",
                        "salary_amount": "115000.00",
                        "salary_currency": "USD",
                    }
                ]
            },
        )

        # ------------------------------------------------------------------
        # 4. Real Asynchronous Task Execution & State Transitions
        # ------------------------------------------------------------------
        task_run, created = dispatch_background_task(
            task_sync_data_source,
            org_a,
            task_name="sync_data_source",
            idempotency_key=f"cloud-sync:{ds_a.id}",
            data_source_id=str(ds_a.id),
        )
        assert created is True
        finished = poll_task_completion(task_run.id, timeout_seconds=30)
        assert finished.status == BackgroundTaskRun.Status.COMPLETED, (
            f"Task failed: {finished.error_message}"
        )
        assert finished.started_at is not None and finished.completed_at is not None
        assert finished.duration_ms >= 1
        assert finished.result_json.get("records_extracted", 0) >= 1, (
            f"Expected >=1 extracted: {finished.result_json}"
        )
        assert finished.result_json.get("records_created", 0) >= 1, (
            f"Expected >=1 created: {finished.result_json}"
        )
        assert Employee.objects.filter(organization=org_a, data_source=ds_a).count() >= 1
        assert Employee.objects.filter(organization=org_b, data_source=ds_a).count() == 0
        print(f"[PASS] 4. Real async task COMPLETED in {finished.duration_ms}ms (id={finished.id})")

        # ------------------------------------------------------------------
        # 5. Permanent Failure Classification (No Retry on DataSource.DoesNotExist)
        # ------------------------------------------------------------------
        missing_ds_id = str(uuid.uuid4())
        fail_run, fail_created = dispatch_background_task(
            task_sync_data_source,
            org_a,
            task_name="sync_data_source",
            idempotency_key=f"cloud-fail:{missing_ds_id}",
            data_source_id=missing_ds_id,
        )
        assert fail_created is True
        failed_finished = poll_task_completion(fail_run.id, timeout_seconds=30)
        assert failed_finished.status == BackgroundTaskRun.Status.FAILED, (
            f"Expected FAILED, got {failed_finished.status}"
        )
        assert failed_finished.retry_count == 0, (
            f"Expected 0 retries for permanent DataSource.DoesNotExist, got {failed_finished.retry_count}"
        )
        assert "PERMANENT_MISSING_RESOURCE" in failed_finished.error_message, (
            failed_finished.error_message
        )
        assert "DoesNotExist" in failed_finished.error_message, failed_finished.error_message
        assert "DataSource matching query does not exist" in failed_finished.error_message, (
            failed_finished.error_message
        )
        assert AuditLog.objects.filter(
            organization=org_a,
            action="BACKGROUND_TASK_PERMANENT_FAILURE",
            resource_id=str(failed_finished.id),
        ).exists(), "Expected AuditLog entry for permanent failure"
        assert classify_task_exception(TimeoutError("timeout"))[0] is True
        assert classify_task_exception(ConnectionError("conn"))[0] is True
        assert classify_task_exception(InvalidTaskConfigurationError("bad"))[0] is False
        print(
            f"[PASS] 5. Permanent failure fast-failed without retry (status=FAILED, retries={failed_finished.retry_count})"
        )

        # ------------------------------------------------------------------
        # 6. Multi-Worker Concurrent Idempotency & Partial Unique Constraint
        # ------------------------------------------------------------------
        concurrent_key = f"cloud-concurrent:{suffix}"
        barrier = threading.Barrier(8)

        def _concurrent_dispatch():
            try:
                barrier.wait(timeout=10)
                return dispatch_background_task(
                    task_sync_data_source,
                    org_a,
                    "sync_data_source",
                    concurrent_key,
                    None,
                    data_source_id=str(ds_a.id),
                )
            finally:
                connection.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(_concurrent_dispatch) for _ in range(8)]
            results = [f.result() for f in futures]

        created_flags = [c for _, c in results]
        run_ids = {r.id for r, _ in results}
        assert created_flags.count(True) == 1, f"Expected 1 created, got {created_flags}"
        assert len(run_ids) == 1, f"Expected 1 unique task run ID, got {len(run_ids)}"
        poll_task_completion(next(iter(run_ids)), timeout_seconds=30)

        # Same key across different orgs must succeed independently
        run_org_a, c_a = dispatch_background_task(
            task_sync_data_source,
            org_a,
            task_name="sync_data_source",
            idempotency_key=f"shared-org-key-{suffix}",
            data_source_id=str(ds_a.id),
        )
        run_org_b, c_b = dispatch_background_task(
            task_sync_data_source,
            org_b,
            task_name="sync_data_source",
            idempotency_key=f"shared-org-key-{suffix}",
            data_source_id=str(ds_b.id),
        )
        assert c_a is True and c_b is True and run_org_a.id != run_org_b.id
        poll_task_completion(run_org_a.id, timeout_seconds=30)
        poll_task_completion(run_org_b.id, timeout_seconds=30)

        # Direct PostgreSQL partial unique constraint enforcement
        BackgroundTaskRun.objects.create(
            organization=org_a,
            task_name="constraint_probe",
            idempotency_key=f"pg-constraint-{suffix}",
            status=BackgroundTaskRun.Status.RUNNING,
        )
        try:
            BackgroundTaskRun.objects.create(
                organization=org_a,
                task_name="constraint_probe",
                idempotency_key=f"pg-constraint-{suffix}",
                status=BackgroundTaskRun.Status.PENDING,
            )
            raise AssertionError("Expected IntegrityError from partial unique constraint")
        except IntegrityError:
            pass
        print(
            "[PASS] 6. Multi-worker concurrent idempotency, org isolation & partial unique constraint"
        )

        # ------------------------------------------------------------------
        # 7. Live Celery Beat Scheduled Execution
        # ------------------------------------------------------------------
        now = timezone.now()
        due_sched = SyncSchedule.objects.create(
            organization=org_a,
            data_source=ds_a,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=True,
            next_run_at=now - timedelta(seconds=5),
        )
        disabled_sched = SyncSchedule.objects.create(
            organization=org_b,
            data_source=ds_b,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=False,
            next_run_at=now - timedelta(seconds=5),
        )

        # Wait for Celery Beat (polling every 3s in CI) to claim and dispatch due_sched
        beat_deadline = time.monotonic() + 30
        beat_dispatched = False
        while time.monotonic() < beat_deadline:
            due_sched.refresh_from_db()
            if due_sched.last_run_at is not None and due_sched.next_run_at > now:
                beat_dispatched = True
                break
            time.sleep(1.0)

        assert beat_dispatched, "Celery Beat did not dispatch due SyncSchedule within 30s"
        disabled_sched.refresh_from_db()
        assert disabled_sched.last_run_at is None, "Disabled schedule should not be dispatched"

        beat_run = (
            BackgroundTaskRun.objects.filter(
                organization=org_a, idempotency_key=f"schedule:{due_sched.id}"
            )
            .order_by("-created_at")
            .first()
        )
        assert beat_run is not None, "Beat did not create BackgroundTaskRun"
        finished_beat = poll_task_completion(beat_run.id, timeout_seconds=30)
        assert finished_beat.status == BackgroundTaskRun.Status.COMPLETED
        print("[PASS] 7. Live Celery Beat periodic dispatch & disabled schedule skip verified")

    finally:
        if org_a is not None:
            org_a.delete()
        if org_b is not None:
            org_b.delete()
        print("[PASS] 8. Synthetic test data cleaned up")


if __name__ == "__main__":
    main()
