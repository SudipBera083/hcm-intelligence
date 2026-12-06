"""
Celery Task Entry Points for Integrations.

Delegates implementation to cohesive service modules under apps.integrations.services
while preserving Celery task names, registration, and public module exports.
"""

import redis  # noqa: F401 - preserved for test patching compatibility
from celery import shared_task
from django.utils import timezone

from .models import SyncSchedule
from .services.task_dispatch import (
    compute_next_run,
    dispatch_background_task,
    dispatch_due_schedules_batch,
)
from .services.task_errors import (
    InvalidTaskConfigurationError,
    PermanentTaskError,
    SanitizedTaskError,
    _sanitize_error_detail,
)
from .services.task_execution import (
    ACTIVE_TASK_STATUSES,
    TERMINAL_TASK_STATUSES,
    _execute_tracked_task,
    _get_validated_data_source_and_connector,
    _run_sync_for_source,
)
from .services.task_monitoring import (
    WORKER_HEALTH_CACHE_KEY,
    WORKER_HEALTH_CACHE_TTL_SECONDS,
    check_celery_workers_health,
    check_redis_health,
)
from .services.task_recovery import recover_stale_running_tasks
from .services.task_retry import PERMANENT_HTTP_STATUSES, classify_task_exception

__all__ = [
    "ACTIVE_TASK_STATUSES",
    "TERMINAL_TASK_STATUSES",
    "WORKER_HEALTH_CACHE_KEY",
    "WORKER_HEALTH_CACHE_TTL_SECONDS",
    "PERMANENT_HTTP_STATUSES",
    "PermanentTaskError",
    "InvalidTaskConfigurationError",
    "SanitizedTaskError",
    "_sanitize_error_detail",
    "classify_task_exception",
    "check_redis_health",
    "check_celery_workers_health",
    "dispatch_background_task",
    "compute_next_run",
    "_get_validated_data_source_and_connector",
    "_run_sync_for_source",
    "_execute_tracked_task",
    "recover_stale_running_tasks",
    "task_sync_data_source",
    "task_extract_employees",
    "task_extract_assignments",
    "task_run_scheduled_sync",
    "task_dispatch_due_schedules",
]


@shared_task(bind=True, max_retries=3)
def task_sync_data_source(self, task_run_id: str, organization_id: str, data_source_id: str):
    return _execute_tracked_task(
        self, task_run_id, lambda: _run_sync_for_source(organization_id, data_source_id)
    )


@shared_task(bind=True, max_retries=3)
def task_extract_employees(self, task_run_id: str, organization_id: str, data_source_id: str):
    def _extract():
        ds, connector = _get_validated_data_source_and_connector(organization_id, data_source_id)
        ext = connector.extract_records(ds)
        return {"success": ext.success, "employee_count": len(ext.employees), "mode": ext.mode}

    return _execute_tracked_task(self, task_run_id, _extract)


@shared_task(bind=True, max_retries=3)
def task_extract_assignments(self, task_run_id: str, organization_id: str, data_source_id: str):
    def _extract():
        ds, connector = _get_validated_data_source_and_connector(organization_id, data_source_id)
        ext = connector.extract_records(ds)
        return {"success": ext.success, "assignment_count": len(ext.assignments), "mode": ext.mode}

    return _execute_tracked_task(self, task_run_id, _extract)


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
    return dispatch_due_schedules_batch(
        task_run_scheduled_sync,
        dispatch_fn=dispatch_background_task,
    )
