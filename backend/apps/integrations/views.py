from django.db.models import Count
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.mixins import OrganizationScopedMixin
from apps.employees.models import Employee

from .connectors import get_connector, ingest_extracted_records
from .models import AuditLog, DataSource, IntegrationExecution
from .serializers import (
    AuditLogSerializer,
    DataSourceSerializer,
    IntegrationExecutionSerializer,
)


class DataSourceViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    """Manage connected HR data sources for the organization."""

    queryset = DataSource.objects.all()
    serializer_class = DataSourceSerializer
    filterset_fields = ["source_type", "connection_status", "is_active"]
    search_fields = ["name", "base_url"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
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
        connector = get_connector(data_source.source_type)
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
        started_at = timezone.now()

        connector = get_connector(data_source.source_type)
        result = connector.test_connection(data_source)
        extraction = connector.extract_records(data_source) if result.success else None
        completed_at = timezone.now()
        duration_ms = max(1, int((completed_at - started_at).total_seconds() * 1000))

        ingested_count = 0
        if result.success and extraction and extraction.success and extraction.employees:
            ingested_count, _ = ingest_extracted_records(org, data_source, extraction)

        emp_count = Employee.objects.filter(
            organization=org, data_source=data_source
        ).count()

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

        execution = IntegrationExecution.objects.create(
            organization=org,
            data_source=data_source,
            status=exec_status,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=duration_ms,
            records_processed=(ingested_count or emp_count) if exec_status == IntegrationExecution.Status.SUCCESS else 0,
            records_failed=0,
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


class IntegrationExecutionViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    """Monitor integration execution runs, durations, and retry history."""

    queryset = IntegrationExecution.objects.select_related("data_source").all()
    serializer_class = IntegrationExecutionSerializer
    filterset_fields = ["data_source", "status"]
    ordering_fields = ["created_at", "duration_ms", "records_processed"]

    @action(detail=True, methods=["post"], url_path="retry")
    def retry(self, request, pk=None):
        """Retry an existing integration execution and increment retry_count."""
        execution = self.get_object()
        data_source = execution.data_source
        started_at = timezone.now()
        result = get_connector(data_source.source_type).test_connection(data_source)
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


class AuditLogViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only organization audit log."""

    queryset = AuditLog.objects.select_related("actor").all()
    serializer_class = AuditLogSerializer
    filterset_fields = ["action", "resource_type"]
    search_fields = ["action", "resource_type", "resource_id"]
