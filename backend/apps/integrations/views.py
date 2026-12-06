import secrets

from django.db.models import Avg, Count, Prefetch, Sum
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.mixins import OrganizationScopedMixin
from apps.accounts.permissions import (
    IsAnalystOrAdminOrReadOnly,
    IsOrganizationAdminOrReadOnly,
)
from apps.employees.models import Employee
from apps.quality.models import ReconciliationResult, ValidationResult, ValidationRule

from .connectors import (
    UnsupportedConnectorError,
    get_connector,
    ingest_extracted_records,
)
from .models import (
    AuditLog,
    BackgroundTaskRun,
    DataSource,
    IntegrationExecution,
    SyncSchedule,
    WebhookDelivery,
    WebhookEndpoint,
)
from .serializers import (
    AuditLogSerializer,
    BackgroundTaskRunSerializer,
    DataSourceSerializer,
    IntegrationExecutionSerializer,
    SyncScheduleSerializer,
    WebhookDeliverySerializer,
    WebhookEndpointSerializer,
)
from .tasks import (
    check_celery_workers_health,
    check_redis_health,
    compute_next_run,
    dispatch_background_task,
    task_run_scheduled_sync,
    task_sync_data_source,
)
from .webhooks import deliver_webhook


def _resolve_connector_or_bad_request(source_type: str):
    """Resolve connector instance or return a 400 Bad Request Response for invalid types."""
    try:
        return get_connector(source_type), None
    except UnsupportedConnectorError as exc:
        return None, Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class DataSourceViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    """Manage connected HR data sources for the organization."""

    queryset = DataSource.objects.all()
    serializer_class = DataSourceSerializer
    permission_classes = [IsAnalystOrAdminOrReadOnly]
    filterset_fields = ["source_type", "connection_status", "is_active"]
    search_fields = ["name", "base_url"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .prefetch_related(
                Prefetch(
                    "executions",
                    queryset=IntegrationExecution.objects.order_by("-created_at"),
                    to_attr="_prefetched_executions",
                )
            )
            .annotate(employee_count=Count("employees", distinct=True))
            .order_by("name", "id")
        )

    def perform_create(self, serializer):
        instance = serializer.save(organization=self.get_organization())
        AuditLog.objects.create(
            organization=self.get_organization(),
            actor=self.request.user,
            action="DATA_SOURCE_CREATED",
            resource_type="DataSource",
            resource_id=str(instance.id),
            details_json={"name": instance.name, "source_type": instance.source_type},
        )

    @action(detail=True, methods=["post"], url_path="test-connection")
    def test_connection(self, request, pk=None):
        data_source = self.get_object()
        connector, err_response = _resolve_connector_or_bad_request(data_source.source_type)
        if err_response is not None:
            return err_response
        result = connector.test_connection(data_source)

        data_source.connection_status = result.status
        data_source.save(update_fields=["connection_status", "updated_at"])

        AuditLog.objects.create(
            organization=self.get_organization(),
            actor=request.user,
            action="DATA_SOURCE_TESTED",
            resource_type="DataSource",
            resource_id=str(data_source.id),
            details_json={
                "name": data_source.name,
                "status": result.status,
                "success": result.success,
            },
        )

        return Response(
            {
                "success": result.success,
                "connection_status": result.status,
                "message": result.message,
                "details": result.details,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="sync")
    def sync(self, request, pk=None):
        """Execute a connector sync and record an IntegrationExecution telemetry row."""
        data_source = self.get_object()
        org = self.get_organization()
        connector, err_response = _resolve_connector_or_bad_request(data_source.source_type)
        if err_response is not None:
            return err_response
        started_at = timezone.now()

        result = connector.test_connection(data_source)
        extraction = connector.extract_records(data_source) if result.success else None
        completed_at = timezone.now()
        duration_ms = max(1, int((completed_at - started_at).total_seconds() * 1000))

        sync_counts = None
        if result.success and extraction and extraction.success and extraction.employees:
            sync_counts = ingest_extracted_records(org, data_source, extraction)

        emp_count = Employee.objects.filter(organization=org, data_source=data_source).count()

        if result.success and (extraction is None or extraction.success):
            exec_status = IntegrationExecution.Status.SUCCESS
            data_source.connection_status = DataSource.ConnectionStatus.CONNECTED
            data_source.last_synced_at = completed_at
            data_source.save(update_fields=["connection_status", "last_synced_at", "updated_at"])
        else:
            exec_status = IntegrationExecution.Status.FAILED
            data_source.connection_status = result.status
            data_source.save(update_fields=["connection_status", "updated_at"])

        err_msg = ""
        if not result.success:
            err_msg = result.message
        elif extraction and not extraction.success:
            err_msg = extraction.error_message

        is_ok = exec_status == IntegrationExecution.Status.SUCCESS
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
            actor=request.user,
            action="DATA_SOURCE_SYNCED",
            resource_type="IntegrationExecution",
            resource_id=str(execution.id),
            details_json={"source": data_source.name, "status": exec_status},
        )

        return Response(
            IntegrationExecutionSerializer(execution).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="sync-async")
    def sync_async(self, request, pk=None):
        """Dispatch an idempotent asynchronous Celery synchronization task."""
        data_source = self.get_object()
        org = self.get_organization()
        task_run, created = dispatch_background_task(
            task_sync_data_source,
            org,
            task_name="sync_data_source",
            idempotency_key=f"sync:{data_source.id}",
            triggered_by=request.user,
            data_source_id=str(data_source.id),
        )
        http_status = status.HTTP_202_ACCEPTED if created else status.HTTP_409_CONFLICT
        return Response(
            {
                "duplicate_prevented": not created,
                "task": BackgroundTaskRunSerializer(task_run).data,
            },
            status=http_status,
        )


class IntegrationExecutionViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    """Monitor integration execution runs, durations, and retry history."""

    queryset = IntegrationExecution.objects.select_related("data_source").all()
    serializer_class = IntegrationExecutionSerializer
    permission_classes = [IsAnalystOrAdminOrReadOnly]
    filterset_fields = ["data_source", "status"]
    ordering_fields = ["created_at", "duration_ms", "records_processed"]

    @action(detail=True, methods=["post"], url_path="retry")
    def retry(self, request, pk=None):
        """Retry an existing integration execution and increment retry_count."""
        execution = self.get_object()
        data_source = execution.data_source
        connector, err_response = _resolve_connector_or_bad_request(data_source.source_type)
        if err_response is not None:
            return err_response
        started_at = timezone.now()
        result = connector.test_connection(data_source)
        completed_at = timezone.now()

        execution.retry_count += 1
        execution.started_at = started_at
        execution.completed_at = completed_at
        execution.duration_ms = max(1, int((completed_at - started_at).total_seconds() * 1000))
        execution.status = (
            IntegrationExecution.Status.SUCCESS
            if result.success
            else IntegrationExecution.Status.FAILED
        )
        execution.error_message = "" if result.success else result.message
        execution.save()

        return Response(
            IntegrationExecutionSerializer(execution).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="sync-async")
    def sync_async(self, request, pk=None):
        """Dispatch an idempotent asynchronous Celery synchronization task."""
        data_source = self.get_object()
        org = self.get_organization()
        task_run, created = dispatch_background_task(
            task_sync_data_source,
            org,
            task_name="sync_data_source",
            idempotency_key=f"sync:{data_source.id}",
            triggered_by=request.user,
            data_source_id=str(data_source.id),
        )
        http_status = status.HTTP_202_ACCEPTED if created else status.HTTP_409_CONFLICT
        return Response(
            {
                "duplicate_prevented": not created,
                "task": BackgroundTaskRunSerializer(task_run).data,
            },
            status=http_status,
        )


class AuditLogViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only organization audit log."""

    queryset = AuditLog.objects.select_related("actor").all()
    serializer_class = AuditLogSerializer
    filterset_fields = ["action", "resource_type"]
    search_fields = ["action", "resource_type", "resource_id"]


class BackgroundTaskRunViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    """Inspect asynchronous Celery task runs, durations, retries, and errors."""

    queryset = BackgroundTaskRun.objects.select_related("triggered_by").all()
    serializer_class = BackgroundTaskRunSerializer
    filterset_fields = ["task_name", "status"]
    search_fields = ["task_name", "celery_task_id", "idempotency_key"]


class SyncScheduleViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    """Configure and trigger periodic synchronization schedules per data source."""

    queryset = SyncSchedule.objects.select_related("data_source").all()
    serializer_class = SyncScheduleSerializer
    permission_classes = [IsAnalystOrAdminOrReadOnly]
    filterset_fields = ["frequency", "is_enabled"]

    def perform_create(self, serializer):
        freq = serializer.validated_data.get("frequency", SyncSchedule.Frequency.MANUAL)
        enabled = serializer.validated_data.get("is_enabled", False)
        next_run = compute_next_run(freq) if enabled else None
        serializer.save(organization=self.get_organization(), next_run_at=next_run)

    def perform_update(self, serializer):
        instance = serializer.save()
        instance.next_run_at = compute_next_run(instance.frequency) if instance.is_enabled else None
        instance.save(update_fields=["next_run_at", "updated_at"])

    @action(detail=True, methods=["post"], url_path="trigger")
    def trigger(self, request, pk=None):
        sched = self.get_object()
        org = self.get_organization()
        if not sched.is_enabled:
            return Response(
                {"detail": "Schedule is disabled."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        task_run, created = dispatch_background_task(
            task_run_scheduled_sync,
            org,
            task_name="scheduled_sync",
            idempotency_key=f"sync:{sched.data_source_id}",
            triggered_by=request.user,
            schedule_id=str(sched.id),
        )
        return Response(
            {
                "duplicate_prevented": not created,
                "task": BackgroundTaskRunSerializer(task_run).data,
            },
            status=status.HTTP_202_ACCEPTED if created else status.HTTP_409_CONFLICT,
        )


class WebhookEndpointViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    """Manage organization outbound webhook endpoints (Admin-only mutations)."""

    queryset = WebhookEndpoint.objects.all()
    serializer_class = WebhookEndpointSerializer
    permission_classes = [IsOrganizationAdminOrReadOnly]
    filterset_fields = ["is_active"]

    @action(detail=True, methods=["post"], url_path="rotate-secret")
    def rotate_secret(self, request, pk=None):
        """Rotate webhook signing secret and record audit log (never returns raw secret)."""
        endpoint = self.get_object()
        endpoint.signing_secret = secrets.token_urlsafe(32)
        endpoint.save(update_fields=["signing_secret", "updated_at"])
        AuditLog.objects.create(
            organization=self.get_organization(),
            actor=request.user,
            action="WEBHOOK_SECRET_ROTATED",
            resource_type="WebhookEndpoint",
            resource_id=str(endpoint.id),
        )
        return Response({"rotated": True, "has_signing_secret": True}, status=status.HTTP_200_OK)


class WebhookDeliveryViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    """Inspect outbound webhook deliveries and retry failed deliveries."""

    queryset = WebhookDelivery.objects.select_related("endpoint").all()
    serializer_class = WebhookDeliverySerializer
    permission_classes = [IsOrganizationAdminOrReadOnly]
    filterset_fields = ["endpoint", "event_type", "status"]

    @action(detail=True, methods=["post"], url_path="retry")
    def retry(self, request, pk=None):
        delivery = self.get_object()
        updated = deliver_webhook(delivery)
        return Response(WebhookDeliverySerializer(updated).data, status=status.HTTP_200_OK)


class MonitoringSummaryView(APIView):
    """Aggregated reliability & observability metrics for the Monitoring dashboard."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        if not user.organization_id:
            return Response(
                {"detail": "User is not assigned to an organization."},
                status=status.HTTP_403_FORBIDDEN,
            )
        org = user.organization

        tasks = BackgroundTaskRun.objects.filter(organization=org)
        execs = IntegrationExecution.objects.filter(organization=org)

        running_tasks = tasks.filter(status=BackgroundTaskRun.Status.RUNNING).count()
        retrying_tasks = tasks.filter(status=BackgroundTaskRun.Status.RETRYING).count()
        pending_tasks = tasks.filter(status=BackgroundTaskRun.Status.PENDING).count()
        completed_tasks = tasks.filter(status=BackgroundTaskRun.Status.COMPLETED).count()
        failed_tasks = tasks.filter(status=BackgroundTaskRun.Status.FAILED).count()

        avg_dur = execs.aggregate(avg=Avg("duration_ms"))["avg"] or 0
        total_retries = (execs.aggregate(s=Sum("retry_count"))["s"] or 0) + (
            tasks.aggregate(s=Sum("retry_count"))["s"] or 0
        )

        last_ok = (
            execs.filter(status=IntegrationExecution.Status.SUCCESS)
            .select_related("data_source")
            .order_by("-completed_at")
            .first()
        )
        critical_validations = ValidationResult.objects.filter(
            organization=org,
            status=ValidationResult.Status.OPEN,
            severity=ValidationRule.Severity.CRITICAL,
        ).count()
        critical_mismatches = ReconciliationResult.objects.filter(
            organization=org,
            resolution_status__in=[
                ReconciliationResult.ResolutionStatus.OPEN,
                ReconciliationResult.ResolutionStatus.INVESTIGATING,
            ],
            severity=ValidationRule.Severity.CRITICAL,
        ).count()

        redis_health = check_redis_health()
        worker_health = check_celery_workers_health()

        return Response(
            {
                "pending_tasks": pending_tasks,
                "pending_jobs": pending_tasks,
                "running_tasks": running_tasks,
                "retrying_tasks": retrying_tasks,
                "completed_tasks": completed_tasks,
                "failed_tasks": failed_tasks,
                "total_retries": total_retries,
                "avg_duration_ms": round(avg_dur, 1),
                "last_successful_sync": {
                    "data_source": last_ok.data_source.name,
                    "completed_at": last_ok.completed_at,
                }
                if last_ok
                else None,
                "critical_alerts": critical_validations + critical_mismatches,
                "active_workers": worker_health["active_workers"],
                "worker_status": worker_health,
                "redis_available": bool(redis_health.get("available")),
                "redis_status": redis_health,
            }
        )
