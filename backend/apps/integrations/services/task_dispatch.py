"""Idempotent task dispatcher and schedule-slot helpers."""

from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.utils import timezone

from ..models import BackgroundTaskRun, SyncSchedule
from .task_execution import ACTIVE_TASK_STATUSES


def compute_next_run(frequency: str, from_time=None):
    base = from_time or timezone.now()
    if frequency == SyncSchedule.Frequency.HOURLY:
        return base + timedelta(hours=1)
    if frequency == SyncSchedule.Frequency.DAILY:
        return base + timedelta(days=1)
    if frequency == SyncSchedule.Frequency.WEEKLY:
        return base + timedelta(weeks=1)
    return None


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
            async_res = task_fn.apply(args=(str(task_run.id), str(organization.id)), kwargs=kwargs)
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
        task_run.save(update_fields=["status", "completed_at", "error_message", "updated_at"])

    return task_run, True


def dispatch_due_schedules_batch(scheduled_sync_task, dispatch_fn=None) -> dict:
    """
    Discover due, enabled SyncSchedule records, claim each schedule slot
    transactionally, and enqueue asynchronous sync tasks.
    """
    dispatch = dispatch_fn or dispatch_background_task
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

            _, created = dispatch(
                scheduled_sync_task,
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
