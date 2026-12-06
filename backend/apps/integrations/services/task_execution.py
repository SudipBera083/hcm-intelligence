"""Task execution lifecycle, connector sync runner, and terminal-state tracking."""

from typing import Any

from celery.exceptions import MaxRetriesExceededError
from django.db import transaction
from django.utils import timezone

from apps.employees.models import Employee

from ..connectors import get_connector, ingest_extracted_records
from ..models import AuditLog, BackgroundTaskRun, DataSource, IntegrationExecution
from ..webhooks import dispatch_webhook_event
from .task_errors import InvalidTaskConfigurationError, SanitizedTaskError, _sanitize_error_detail
from .task_retry import classify_task_exception

ACTIVE_TASK_STATUSES = (
    BackgroundTaskRun.Status.PENDING,
    BackgroundTaskRun.Status.RUNNING,
    BackgroundTaskRun.Status.RETRYING,
)
TERMINAL_TASK_STATUSES = (
    BackgroundTaskRun.Status.COMPLETED,
    BackgroundTaskRun.Status.FAILED,
)


def _get_validated_data_source_and_connector(organization_id: str, data_source_id: str):
    """Validate IDs, tenant ownership, and supported connector type before execution."""
    if not organization_id or not data_source_id:
        raise InvalidTaskConfigurationError("Both organization_id and data_source_id are required.")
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
    if (
        result.success
        and extraction
        and extraction.success
        and (extraction.employees or extraction.assignments)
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
        task_run.celery_task_id = str(getattr(self.request, "id", "") or task_run.celery_task_id)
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
            latest.save(update_fields=["retry_count", "status", "error_message", "updated_at"])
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
                latest.result_json if latest.status == BackgroundTaskRun.Status.COMPLETED else None
            )
        latest.status = BackgroundTaskRun.Status.FAILED
        latest.retry_count = self.request.retries
        latest.completed_at = completed_at
        latest.duration_ms = duration_ms
        if not is_transient:
            latest.error_message = f"[{classification}] {exc_class_name}: {safe_detail}"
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
