"""Stale RUNNING task recovery service."""

from datetime import timedelta

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from ..models import AuditLog, BackgroundTaskRun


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
