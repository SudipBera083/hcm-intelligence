"""
Celery Task Services & Synchronization Tasks (Day 4).

- Reusable task dispatcher with idempotency / overlapping-job prevention.
- Graceful Redis availability check (never crashes local dev when Redis is offline).
- Tasks for data source synchronization, employee extraction, assignment extraction,
  and scheduled synchronization.
"""

from datetime import timedelta
from typing import Any

import redis
from celery import current_app, shared_task
from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.utils import timezone

from apps.employees.models import Employee

from .connectors import get_connector, ingest_extracted_records
from .models import (
    AuditLog,
    BackgroundTaskRun,
    DataSource,
    IntegrationExecution,
    SyncSchedule,
)
from .webhooks import dispatch_webhook_event


ACTIVE_TASK_STATUSES = (
    BackgroundTaskRun.Status.PENDING,
    BackgroundTaskRun.Status.RUNNING,
    BackgroundTaskRun.Status.RETRYING,
)

WORKER_HEALTH_CACHE_KEY = "hcm:monitoring:celery_workers"
WORKER_HEALTH_CACHE_TTL_SECONDS = 10


def check_redis_health() -> dict[str, Any]:
    """Check whether Redis broker is reachable without exposing URL credentials."""
    broker_url = getattr(settings, "CELERY_BROKER_URL", "")
    eager = bool(getattr(settings, "CELERY_TASK_ALWAYS_EAGER", True))
    if eager:
        return {
            "available": False,
            "eager_mode": True,
            "error": "",
        }
    if not broker_url:
        return {
            "available": False,
            "eager_mode": eager,
            "error": "CELERY_BROKER_URL is not configured.",
        }
    try:
        client = redis.Redis.from_url(
            broker_url, socket_connect_timeout=0.3, socket_timeout=0.3
        )
        client.ping()
        return {"available": True, "eager_mode": eager, "error": ""}
    except Exception as exc:
        return {
            "available": False,
            "eager_mode": eager,
            "error": f"Redis unavailable ({exc.__class__.__name__}). Set CELERY_TASK_ALWAYS_EAGER=True for local eager execution.",
        }


def check_celery_workers_health(timeout: float = 0.5) -> dict[str, Any]:
    """
    Inspect live Celery workers with short timeout and brief caching.
    Never claims distributed workers are verified in eager mode or when Redis is offline.
    """
    eager = bool(getattr(settings, "CELERY_TASK_ALWAYS_EAGER", True))
    if eager:
        return {
            "available": False,
            "active_workers": 0,
            "eager_mode": True,
            "verified": False,
            "note": "Eager mode enabled; distributed workers are not verified.",
        }

    cached = cache.get(WORKER_HEALTH_CACHE_KEY)
    if cached is not None:
        return cached

    redis_health = check_redis_health()
    if not redis_health.get("available"):
        result = {
            "available": False,
            "active_workers": 0,
            "eager_mode": False,
            "verified": False,
            "note": "Redis broker unavailable; worker inspection skipped.",
        }
        cache.set(WORKER_HEALTH_CACHE_KEY, result, WORKER_HEALTH_CACHE_TTL_SECONDS)
        return result

    try:
        responses = current_app.control.inspect(timeout=timeout).ping() or {}
        active_count = len(responses)
        result = {
            "available": active_count > 0,
            "active_workers": active_count,
            "eager_mode": False,
            "verified": True,
            "note": "" if active_count > 0 else "No active Celery workers responded to ping.",
        }
    except Exception as exc:
        result = {
            "available": False,
            "active_workers": 0,
            "eager_mode": False,
            "verified": False,
            "note": f"Worker inspection failed ({exc.__class__.__name__}).",
        }

    cache.set(WORKER_HEALTH_CACHE_KEY, result, WORKER_HEALTH_CACHE_TTL_SECONDS)
    return result


def dispatch_background_task(
    task_fn,
    organization,
    task_name: str,
    idempotency_key: str,
    triggered_by=None,
    **kwargs,
) -> tuple[BackgroundTaskRun, bool]:
    """
    Transaction-safe Celery task dispatcher with DB-enforced active idempotency.
    Returns (BackgroundTaskRun, created_new: bool).
    """
    with transaction.atomic():
        if idempotency_key:
            existing = (
                BackgroundTaskRun.objects.select_for_update()
                .filter(
                    organization=organization,
                    idempotency_key=idempotency_key,
                    status__in=ACTIVE_TASK_STATUSES,
                )
                .first()
            )
            if existing:
                return existing, False

        try:
            with transaction.atomic():
                task_run = BackgroundTaskRun.objects.create(
                    organization=organization,
                    task_name=task_name,
                    idempotency_key=idempotency_key,
                    status=BackgroundTaskRun.Status.PENDING,
                    max_retries=getattr(settings, "CELERY_TASK_MAX_RETRIES", 3),
                    triggered_by=triggered_by,
                )
        except IntegrityError:
            if idempotency_key:
                existing = BackgroundTaskRun.objects.filter(
                    organization=organization,
                    idempotency_key=idempotency_key,
                    status__in=ACTIVE_TASK_STATUSES,
                ).first()
                if existing:
                    return existing, False
            raise

    try:
        if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
            async_res = task_fn.apply(
                args=(str(task_run.id), str(organization.id)), kwargs=kwargs
            )
        else:
            async_res = task_fn.delay(str(task_run.id), str(organization.id), **kwargs)
        if not task_run.celery_task_id and getattr(async_res, "id", None):
            task_run.celery_task_id = str(async_res.id)
            task_run.save(update_fields=["celery_task_id", "updated_at"])
        task_run.refresh_from_db()
    except Exception as exc:
        task_run.status = BackgroundTaskRun.Status.FAILED
        task_run.completed_at = timezone.now()
        task_run.error_message = (
            f"Broker dispatch failed ({exc.__class__.__name__}). "
            "Ensure Redis is running or enable CELERY_TASK_ALWAYS_EAGER=True."
        )
        task_run.save(
            update_fields=["status", "completed_at", "error_message", "updated_at"]
        )

    return task_run, True


def _run_sync_for_source(organization_id: str, data_source_id: str) -> dict[str, Any]:
    data_source = DataSource.objects.select_related("organization").get(
        id=data_source_id, organization_id=organization_id
    )
    org = data_source.organization
    started_at = timezone.now()

    connector = get_connector(data_source.source_type)
    result = connector.test_connection(data_source)
    extraction = connector.extract_records(data_source) if result.success else None
    completed_at = timezone.now()
    duration_ms = max(1, int((completed_at - started_at).total_seconds() * 1000))

    sync_counts = None
    if result.success and extraction and extraction.success and (
        extraction.employees or extraction.assignments
    ):
        sync_counts = ingest_extracted_records(org, data_source, extraction)

    emp_count = Employee.objects.filter(organization=org, data_source=data_source).count()
    is_ok = result.success and (extraction is None or extraction.success)

    if is_ok:
        exec_status = IntegrationExecution.Status.SUCCESS
        data_source.connection_status = DataSource.ConnectionStatus.CONNECTED
        data_source.last_synced_at = completed_at
        data_source.save(update_fields=["connection_status", "last_synced_at", "updated_at"])
    else:
        exec_status = IntegrationExecution.Status.FAILED
        data_source.connection_status = result.status
        data_source.save(update_fields=["connection_status", "updated_at"])

    err_msg = "" if result.success else result.message
    if result.success and extraction and not extraction.success:
        err_msg = extraction.error_message

    processed = sync_counts.extracted if sync_counts else (emp_count if is_ok else 0)
    execution = IntegrationExecution.objects.create(
        organization=org,
        data_source=data_source,
        status=exec_status,
        started_at=started_at,
        completed_at=completed_at,
        duration_ms=duration_ms,
        records_extracted=sync_counts.extracted if sync_counts else processed,
        records_created=sync_counts.created if sync_counts else 0,
        records_updated=sync_counts.updated if sync_counts else 0,
        records_unchanged=sync_counts.unchanged if sync_counts else (emp_count if is_ok else 0),
        records_processed=processed,
        records_failed=sync_counts.failed if sync_counts else 0,
        error_message=err_msg,
        metadata_json={
            "mode": result.details.get("mode", "connector"),
            "pages_fetched": extraction.pages_fetched if extraction else 0,
        },
    )

    AuditLog.objects.create(
        organization=org,
        action="ASYNC_DATA_SOURCE_SYNCED",
        resource_type="IntegrationExecution",
        resource_id=str(execution.id),
        details_json={"source": data_source.name, "status": exec_status},
    )

    dispatch_webhook_event(
        org,
        "SYNC_COMPLETED" if is_ok else "SYNC_FAILED",
        {
            "data_source_id": str(data_source.id),
            "data_source_name": data_source.name,
            "execution_id": str(execution.id),
            "status": exec_status,
            "records_extracted": execution.records_extracted,
            "records_failed": execution.records_failed,
        },
    )

    return {
        "execution_id": str(execution.id),
        "status": exec_status,
        "records_extracted": execution.records_extracted,
        "records_created": execution.records_created,
        "records_updated": execution.records_updated,
        "records_unchanged": execution.records_unchanged,
    }


def _execute_tracked_task(self, task_run_id: str, fn):
    task_run = BackgroundTaskRun.objects.get(id=task_run_id)
    started_at = timezone.now()
    task_run.status = BackgroundTaskRun.Status.RUNNING
    task_run.started_at = started_at
    task_run.celery_task_id = str(getattr(self.request, "id", "") or task_run.celery_task_id)
    task_run.save(update_fields=["status", "started_at", "celery_task_id", "updated_at"])

    try:
        output = fn()
        completed_at = timezone.now()
        task_run.status = BackgroundTaskRun.Status.COMPLETED
        task_run.completed_at = completed_at
        task_run.duration_ms = max(1, int((completed_at - started_at).total_seconds() * 1000))
        task_run.result_json = output
        task_run.save(
            update_fields=[
                "status",
                "completed_at",
                "duration_ms",
                "result_json",
                "updated_at",
            ]
        )
        return output
    except Exception as exc:
        if self.request.retries < task_run.max_retries:
            task_run.retry_count = self.request.retries + 1
            task_run.status = BackgroundTaskRun.Status.RETRYING
            task_run.error_message = f"Retry {task_run.retry_count}: {exc.__class__.__name__}"
            task_run.save(
                update_fields=["retry_count", "status", "error_message", "updated_at"]
            )
            raise self.retry(exc=exc, countdown=2)

        completed_at = timezone.now()
        task_run.status = BackgroundTaskRun.Status.FAILED
        task_run.completed_at = completed_at
        task_run.duration_ms = max(1, int((completed_at - started_at).total_seconds() * 1000))
        task_run.error_message = str(exc) or exc.__class__.__name__
        task_run.save(
            update_fields=[
                "status",
                "completed_at",
                "duration_ms",
                "error_message",
                "updated_at",
            ]
        )
        raise


@shared_task(bind=True, max_retries=3)
def task_sync_data_source(self, task_run_id: str, organization_id: str, data_source_id: str):
    return _execute_tracked_task(
        self, task_run_id, lambda: _run_sync_for_source(organization_id, data_source_id)
    )


@shared_task(bind=True, max_retries=3)
def task_extract_employees(self, task_run_id: str, organization_id: str, data_source_id: str):
    def _extract():
        ds = DataSource.objects.get(id=data_source_id, organization_id=organization_id)
        ext = get_connector(ds.source_type).extract_records(ds)
        return {"success": ext.success, "employee_count": len(ext.employees), "mode": ext.mode}

    return _execute_tracked_task(self, task_run_id, _extract)


@shared_task(bind=True, max_retries=3)
def task_extract_assignments(self, task_run_id: str, organization_id: str, data_source_id: str):
    def _extract():
        ds = DataSource.objects.get(id=data_source_id, organization_id=organization_id)
        ext = get_connector(ds.source_type).extract_records(ds)
        return {"success": ext.success, "assignment_count": len(ext.assignments), "mode": ext.mode}

    return _execute_tracked_task(self, task_run_id, _extract)


def compute_next_run(frequency: str, from_time=None):
    base = from_time or timezone.now()
    if frequency == SyncSchedule.Frequency.HOURLY:
        return base + timedelta(hours=1)
    if frequency == SyncSchedule.Frequency.DAILY:
        return base + timedelta(days=1)
    if frequency == SyncSchedule.Frequency.WEEKLY:
        return base + timedelta(weeks=1)
    return None


@shared_task(bind=True, max_retries=3)
def task_run_scheduled_sync(self, task_run_id: str, organization_id: str, schedule_id: str):
    def _run():
        sched = SyncSchedule.objects.select_related("data_source").get(
            id=schedule_id, organization_id=organization_id
        )
        if not sched.is_enabled:
            return {"skipped": True, "reason": "Schedule is disabled"}
        res = _run_sync_for_source(organization_id, str(sched.data_source_id))
        now = timezone.now()
        sched.last_run_at = now
        sched.next_run_at = compute_next_run(sched.frequency, now)
        sched.save(update_fields=["last_run_at", "next_run_at", "updated_at"])
        return res

    return _execute_tracked_task(self, task_run_id, _run)


@shared_task(bind=True)
def task_dispatch_due_schedules(self):
    """
    Periodic Celery Beat dispatcher that discovers due, enabled SyncSchedule records,
    claims each schedule transactionally, and enqueues asynchronous sync tasks.
    Individual schedule failures are isolated so the poller continues.
    """
    now = timezone.now()
    due_ids = list(
        SyncSchedule.objects.filter(is_enabled=True)
        .filter(Q(next_run_at__isnull=True) | Q(next_run_at__lte=now))
        .exclude(frequency=SyncSchedule.Frequency.MANUAL)
        .values_list("id", flat=True)
    )

    dispatched = 0
    skipped = 0
    errors: list[dict[str, str]] = []

    for sched_id in due_ids:
        try:
            with transaction.atomic():
                lock_qs = SyncSchedule.objects.select_related("organization", "data_source")
                if connection.features.has_select_for_update_skip_locked:
                    sched = lock_qs.select_for_update(skip_locked=True).filter(id=sched_id).first()
                else:
                    sched = lock_qs.select_for_update().filter(id=sched_id).first()

                if not sched or not sched.is_enabled:
                    skipped += 1
                    continue
                if sched.frequency == SyncSchedule.Frequency.MANUAL:
                    skipped += 1
                    continue
                if sched.next_run_at is not None and sched.next_run_at > now:
                    skipped += 1
                    continue

                # Claim schedule slot before enqueueing to prevent duplicate Beat dispatch
                sched.next_run_at = compute_next_run(sched.frequency, now)
                sched.last_run_at = now
                sched.save(update_fields=["last_run_at", "next_run_at", "updated_at"])
                org = sched.organization

            _, created = dispatch_background_task(
                task_run_scheduled_sync,
                org,
                task_name="scheduled_sync",
                idempotency_key=f"schedule:{sched_id}",
                schedule_id=str(sched_id),
            )
            if created:
                dispatched += 1
            else:
                skipped += 1
        except Exception as exc:
            errors.append({"schedule_id": str(sched_id), "error": exc.__class__.__name__})

    return {
        "checked": len(due_ids),
        "dispatched": dispatched,
        "skipped": skipped,
        "errors": errors,
    }


def recover_stale_running_tasks(
    organization=None,
    stale_after_seconds: int | None = None,
    actor=None,
) -> list[BackgroundTaskRun]:
    """
    Safely transition tasks stuck in RUNNING beyond the stale threshold to FAILED.
    Never auto-retries potentially in-flight tasks; uses row locking to prevent
    concurrent recovery of the same task and records an AuditLog entry.
    """
    threshold = (
        stale_after_seconds
        if stale_after_seconds is not None
        else getattr(settings, "TASK_STALE_RUNNING_SECONDS", 1800)
    )
    now = timezone.now()
    cutoff = now - timedelta(seconds=threshold)

    qs = BackgroundTaskRun.objects.filter(status=BackgroundTaskRun.Status.RUNNING).filter(
        Q(started_at__lt=cutoff) | Q(started_at__isnull=True, updated_at__lt=cutoff)
    )
    if organization is not None:
        qs = qs.filter(organization=organization)

    candidate_ids = list(qs.values_list("id", flat=True))
    recovered: list[BackgroundTaskRun] = []

    for task_id in candidate_ids:
        with transaction.atomic():
            lock_qs = BackgroundTaskRun.objects.select_related("organization")
            if connection.features.has_select_for_update_skip_locked:
                task_run = lock_qs.select_for_update(skip_locked=True).filter(id=task_id).first()
            else:
                task_run = lock_qs.select_for_update().filter(id=task_id).first()

            if not task_run or task_run.status != BackgroundTaskRun.Status.RUNNING:
                continue

            ref_time = task_run.started_at or task_run.updated_at
            if ref_time >= cutoff:
                continue

            reason = (
                f"Recovered stale RUNNING task after exceeding {threshold}s threshold "
                f"(no automatic retry)."
            )
            task_run.status = BackgroundTaskRun.Status.FAILED
            task_run.completed_at = now
            task_run.recovered_at = now
            task_run.recovery_reason = reason
            task_run.error_message = reason
            task_run.save(
                update_fields=[
                    "status",
                    "completed_at",
                    "recovered_at",
                    "recovery_reason",
                    "error_message",
                    "updated_at",
                ]
            )

            AuditLog.objects.create(
                organization=task_run.organization,
                actor=actor,
                action="STALE_TASK_RECOVERED",
                resource_type="BackgroundTaskRun",
                resource_id=str(task_run.id),
                details_json={
                    "task_name": task_run.task_name,
                    "idempotency_key": task_run.idempotency_key,
                    "stale_threshold_seconds": threshold,
                    "reason": reason,
                },
            )
            recovered.append(task_run)

    return recovered
