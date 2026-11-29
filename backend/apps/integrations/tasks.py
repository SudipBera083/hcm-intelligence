"""
Celery Task Services & Synchronization Tasks (Day 4).

- Reusable task dispatcher with idempotency / overlapping-job prevention.
- Graceful Redis availability check (never crashes local dev when Redis is offline).
- Tasks for data source synchronization, employee extraction, assignment extraction,
  and scheduled synchronization.
"""

import json
import re
from datetime import timedelta
from typing import Any

import redis
import requests
from celery import current_app, shared_task
from celery.exceptions import MaxRetriesExceededError
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ObjectDoesNotExist, ValidationError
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
TERMINAL_TASK_STATUSES = (
    BackgroundTaskRun.Status.COMPLETED,
    BackgroundTaskRun.Status.FAILED,
)

WORKER_HEALTH_CACHE_KEY = "hcm:monitoring:celery_workers"
WORKER_HEALTH_CACHE_TTL_SECONDS = 10
_EXPLICIT_SECRET_KEYS = (
    r"(?:x[-_]api[-_]?key|x[-_]auth[-_]?token|"
    r"access[-_]?token|refresh[-_]?token|id[-_]?token|auth[-_]?token|"
    r"api[-_]?key|apikey|client[-_]?secret|secret[-_]?key|passwd)"
)
_PROSE_AMBIGUOUS_SECRET_KEYS = r"(?:password|secret|token)"
_ALL_SECRET_KEYS = rf"(?:{_EXPLICIT_SECRET_KEYS}|{_PROSE_AMBIGUOUS_SECRET_KEYS})"
_CREDENTIAL_URL_RE = re.compile(
    r"(?i)(https?|rediss?|postgres(?:ql)?(?:\+[a-z0-9_+-]+)?)://[^/@\s]+@"
)
_AUTH_HEADER_RE = re.compile(
    r"(?i)(['\"]?authorization['\"]?\s*[:=]\s*['\"]?(?:bearer|basic|token)\s+)([^\s'\";,}\]]+)"
)
_STANDALONE_AUTH_SCHEME_RE = re.compile(
    r"(?i:\b(?:bearer|basic|token)\s+)"
    r"(?:(?=[A-Za-z0-9._~+/=:-]*(?:\d|[._~+/=-]))[A-Za-z0-9._~+/=:-]+"
    r"|(?=[A-Za-z]*[A-Z])(?=[A-Za-z]*[a-z])[A-Za-z]{12,})"
)
_RAW_AUTH_HEADER_RE = re.compile(
    r"(?i)(['\"]?authorization['\"]?\s*[:=]\s*)(?:\"([^\"]{8,})\"|'([^']{8,})'|([A-Za-z0-9._~+/=:-]{8,}))"
)
_KV_DOUBLE_QUOTED_RE = re.compile(
    rf'(?i)(?<!\w)(["\']?{_ALL_SECRET_KEYS}["\']?\s*[=:]\s*")((?:\\.|[^"\\])+)(")'
)
_KV_SINGLE_QUOTED_RE = re.compile(
    rf"(?i)(?<!\w)(['\"]?{_ALL_SECRET_KEYS}['\"]?\s*[=:]\s*')((?:\\.|[^'\\])+)(')"
)
_KV_EQ_RE = re.compile(
    rf"(?i)(?<!\w)({_ALL_SECRET_KEYS}\s*=\s*)([^&\s,;}}\]\'\"]+)"
)
_KV_EXPLICIT_COLON_RE = re.compile(
    rf"(?i)(?<!\w)({_EXPLICIT_SECRET_KEYS}\s*:\s*)([^\s,;}}\]\'\"]+)"
)
_KV_AMBIGUOUS_COLON_RE = re.compile(
    rf"(?i)(?<!\w)({_PROSE_AMBIGUOUS_SECRET_KEYS}\s*:\s*)"
    r"((?-i:(?=[A-Za-z0-9._~+/=@$!%^&*-]*(?:\d|[._~+/=@$!%^&*-]|[A-Za-z0-9]{16,}"
    r"|(?=[A-Za-z]*[A-Z])(?=[A-Za-z]*[a-z])[A-Za-z]{8,})))[^\s,;}\]\'\"]+)"
)
_KV_SECRET_RE = _KV_EQ_RE
_TOKEN_PREFIX_RE = re.compile(
    r"\b(?:AIza[0-9A-Za-z_-]{15,}|sk-[A-Za-z0-9_-]{15,}|gh[pousr]_[A-Za-z0-9]{20,}|xox[abprs]-[A-Za-z0-9-]{15,}|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})\b"
)
PERMANENT_HTTP_STATUSES = {400, 401, 403, 404, 405, 410, 413, 414, 415, 422}
_PERMANENT_FS_ERRORS = (FileNotFoundError, NotADirectoryError, IsADirectoryError, PermissionError)
_PERMANENT_REDIS_ERRORS = tuple(
    err
    for err in (
        getattr(redis.exceptions, "AuthenticationError", None),
        getattr(redis.exceptions, "AuthorizationError", None),
    )
    if err is not None
)


class PermanentTaskError(Exception):
    """Base exception for non-recoverable task errors that must not be retried."""


class InvalidTaskConfigurationError(PermanentTaskError):
    """Raised when task arguments or connector configuration are invalid."""


class SanitizedTaskError(Exception):
    """
    Exception wrapper carrying only redacted diagnostic details so Celery result
    backends and worker logs never receive raw credential-bearing exception text.
    """

    def __init__(
        self,
        message: str,
        *,
        original_exception_class: str = "",
        classification: str = "",
        is_transient: bool = True,
    ):
        super().__init__(message)
        self.original_exception_class = original_exception_class
        self.classification = classification
        self.is_transient = is_transient


def _sanitize_error_detail(exc: Exception) -> str:
    """Redact URL credentials, auth headers, JSON/query/KV secrets, and token formats."""
    raw = str(exc) or exc.__class__.__name__
    sanitized = _CREDENTIAL_URL_RE.sub(r"\1://***@", raw)
    sanitized = _AUTH_HEADER_RE.sub(r"\1***", sanitized)
    sanitized = _STANDALONE_AUTH_SCHEME_RE.sub(
        lambda m: f"{m.group(0).split()[0]} ***", sanitized
    )
    sanitized = _RAW_AUTH_HEADER_RE.sub(
        lambda m: (
            f'{m.group(1)}"***"'
            if m.group(2) is not None
            else (f"{m.group(1)}'***'" if m.group(3) is not None else f"{m.group(1)}***")
        ),
        sanitized,
    )
    sanitized = _KV_DOUBLE_QUOTED_RE.sub(r"\1***\3", sanitized)
    sanitized = _KV_SINGLE_QUOTED_RE.sub(r"\1***\3", sanitized)
    sanitized = _KV_EQ_RE.sub(r"\1***", sanitized)
    sanitized = _KV_EXPLICIT_COLON_RE.sub(r"\1***", sanitized)
    sanitized = _KV_AMBIGUOUS_COLON_RE.sub(r"\1***", sanitized)
    sanitized = _TOKEN_PREFIX_RE.sub("[REDACTED_TOKEN]", sanitized)
    return sanitized[:400]


def classify_task_exception(exc: Exception) -> tuple[bool, str]:
    """
    Classify a task exception as transient (retryable) or permanent (fail fast).
    Returns (is_transient, classification_label).
    """
    if isinstance(exc, SanitizedTaskError):
        return exc.is_transient, exc.classification or (
            "TRANSIENT_RUNTIME" if exc.is_transient else "PERMANENT_TASK_CONFIGURATION"
        )
    if isinstance(exc, PermanentTaskError):
        return False, "PERMANENT_TASK_CONFIGURATION"
    if isinstance(exc, ObjectDoesNotExist):
        return False, "PERMANENT_MISSING_RESOURCE"
    if isinstance(exc, ValidationError):
        return False, "PERMANENT_INVALID_VALUE"
    if isinstance(exc, _PERMANENT_FS_ERRORS):
        return False, "PERMANENT_FILESYSTEM_ERROR"
    if _PERMANENT_REDIS_ERRORS and isinstance(exc, _PERMANENT_REDIS_ERRORS):
        return False, "PERMANENT_REDIS_AUTH_ERROR"
    if isinstance(exc, (TypeError, KeyError)):
        return False, "PERMANENT_INVALID_ARGUMENTS"
    if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError):
        return False, "PERMANENT_INVALID_VALUE"
    if isinstance(exc, requests.HTTPError):
        resp = getattr(exc, "response", None)
        status_code = getattr(resp, "status_code", None)
        if status_code in PERMANENT_HTTP_STATUSES:
            return False, f"PERMANENT_HTTP_{status_code}"
        return True, f"TRANSIENT_HTTP_{status_code or 'ERROR'}"
    if isinstance(
        exc,
        (
            ConnectionError,
            TimeoutError,
            OSError,
            requests.RequestException,
            redis.exceptions.RedisError,
            json.JSONDecodeError,
        ),
    ):
        return True, "TRANSIENT_INFRASTRUCTURE"
    return True, "TRANSIENT_RUNTIME"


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


def _get_validated_data_source_and_connector(organization_id: str, data_source_id: str):
    """Validate IDs, tenant ownership, and supported connector type before execution."""
    if not organization_id or not data_source_id:
        raise InvalidTaskConfigurationError(
            "Both organization_id and data_source_id are required."
        )
    data_source = DataSource.objects.select_related("organization").get(
        id=data_source_id, organization_id=organization_id
    )
    if data_source.source_type not in DataSource.SourceType.values:
        raise InvalidTaskConfigurationError(
            f"Unsupported connector source_type '{data_source.source_type}'."
        )
    return data_source, get_connector(data_source.source_type)


def _run_sync_for_source(organization_id: str, data_source_id: str) -> dict[str, Any]:
    data_source, connector = _get_validated_data_source_and_connector(
        organization_id, data_source_id
    )
    org = data_source.organization
    started_at = timezone.now()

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
    started_at = timezone.now()
    with transaction.atomic():
        task_run = (
            BackgroundTaskRun.objects.select_related("organization")
            .select_for_update()
            .get(id=task_run_id)
        )
        if task_run.status in TERMINAL_TASK_STATUSES:
            return (
                task_run.result_json
                if task_run.status == BackgroundTaskRun.Status.COMPLETED
                else None
            )
        task_run.status = BackgroundTaskRun.Status.RUNNING
        task_run.started_at = started_at
        task_run.celery_task_id = str(
            getattr(self.request, "id", "") or task_run.celery_task_id
        )
        task_run.save(update_fields=["status", "started_at", "celery_task_id", "updated_at"])
        task_max_retries = task_run.max_retries

    output = None
    succeeded = False
    pending_retry_exc: SanitizedTaskError | None = None
    pending_final_exc: SanitizedTaskError | None = None
    is_transient = True
    classification = ""
    exc_class_name = ""
    safe_detail = ""

    try:
        output = fn()
        succeeded = True
    except Exception as exc:
        is_transient, classification = classify_task_exception(exc)
        exc_class_name = (
            exc.original_exception_class
            if isinstance(exc, SanitizedTaskError) and exc.original_exception_class
            else exc.__class__.__name__
        )
        safe_detail = _sanitize_error_detail(exc)
        wrapped_exc = SanitizedTaskError(
            f"[{classification}] {exc_class_name}: {safe_detail}",
            original_exception_class=exc_class_name,
            classification=classification,
            is_transient=is_transient,
        )
        if is_transient and self.request.retries < task_max_retries:
            pending_retry_exc = wrapped_exc
        else:
            pending_final_exc = wrapped_exc

    if succeeded:
        completed_at = timezone.now()
        duration_ms = max(1, int((completed_at - started_at).total_seconds() * 1000))
        with transaction.atomic():
            latest = BackgroundTaskRun.objects.select_for_update().get(id=task_run_id)
            if latest.status in TERMINAL_TASK_STATUSES:
                return (
                    latest.result_json
                    if latest.status == BackgroundTaskRun.Status.COMPLETED
                    else None
                )
            latest.status = BackgroundTaskRun.Status.COMPLETED
            latest.completed_at = completed_at
            latest.duration_ms = duration_ms
            latest.result_json = output
            latest.save(
                update_fields=[
                    "status",
                    "completed_at",
                    "duration_ms",
                    "result_json",
                    "updated_at",
                ]
            )
        return output

    if pending_retry_exc is not None:
        with transaction.atomic():
            latest = BackgroundTaskRun.objects.select_for_update().get(id=task_run_id)
            if latest.status in TERMINAL_TASK_STATUSES:
                return (
                    latest.result_json
                    if latest.status == BackgroundTaskRun.Status.COMPLETED
                    else None
                )
            latest.retry_count = self.request.retries + 1
            latest.status = BackgroundTaskRun.Status.RETRYING
            latest.error_message = (
                f"[{classification}] Retry {latest.retry_count}/{task_max_retries}: "
                f"{exc_class_name}"
            )
            latest.save(
                update_fields=["retry_count", "status", "error_message", "updated_at"]
            )
        try:
            raise self.retry(
                exc=pending_retry_exc,
                countdown=2,
                max_retries=task_max_retries,
            )
        except (MaxRetriesExceededError, SanitizedTaskError):
            pending_final_exc = pending_retry_exc

    completed_at = timezone.now()
    duration_ms = max(1, int((completed_at - started_at).total_seconds() * 1000))
    terminal_org = None
    terminal_task_name = ""
    terminal_retry_count = self.request.retries
    terminal_written = False

    with transaction.atomic():
        latest = (
            BackgroundTaskRun.objects.select_related("organization")
            .select_for_update()
            .get(id=task_run_id)
        )
        if latest.status in TERMINAL_TASK_STATUSES:
            return (
                latest.result_json
                if latest.status == BackgroundTaskRun.Status.COMPLETED
                else None
            )
        latest.status = BackgroundTaskRun.Status.FAILED
        latest.retry_count = self.request.retries
        latest.completed_at = completed_at
        latest.duration_ms = duration_ms
        if not is_transient:
            latest.error_message = (
                f"[{classification}] {exc_class_name}: {safe_detail}"
            )
        else:
            latest.error_message = (
                f"[{classification}] Exhausted {task_max_retries} retries: "
                f"{exc_class_name}: {safe_detail}"
            )
        latest.save(
            update_fields=[
                "status",
                "retry_count",
                "completed_at",
                "duration_ms",
                "error_message",
                "updated_at",
            ]
        )
        terminal_written = True
        terminal_org = latest.organization
        terminal_task_name = latest.task_name
        terminal_retry_count = latest.retry_count

    if terminal_written and not is_transient:
        try:
            AuditLog.objects.create(
                organization=terminal_org,
                action="BACKGROUND_TASK_PERMANENT_FAILURE",
                resource_type="BackgroundTaskRun",
                resource_id=str(task_run_id),
                details_json={
                    "task_name": terminal_task_name,
                    "classification": classification,
                    "exception_class": exc_class_name,
                    "retry_count": terminal_retry_count,
                },
            )
        except Exception:
            pass

    raise pending_final_exc


@shared_task(bind=True, max_retries=3)
def task_sync_data_source(self, task_run_id: str, organization_id: str, data_source_id: str):
    return _execute_tracked_task(
        self, task_run_id, lambda: _run_sync_for_source(organization_id, data_source_id)
    )


@shared_task(bind=True, max_retries=3)
def task_extract_employees(self, task_run_id: str, organization_id: str, data_source_id: str):
    def _extract():
        ds, connector = _get_validated_data_source_and_connector(
            organization_id, data_source_id
        )
        ext = connector.extract_records(ds)
        return {"success": ext.success, "employee_count": len(ext.employees), "mode": ext.mode}

    return _execute_tracked_task(self, task_run_id, _extract)


@shared_task(bind=True, max_retries=3)
def task_extract_assignments(self, task_run_id: str, organization_id: str, data_source_id: str):
    def _extract():
        ds, connector = _get_validated_data_source_and_connector(
            organization_id, data_source_id
        )
        ext = connector.extract_records(ds)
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
