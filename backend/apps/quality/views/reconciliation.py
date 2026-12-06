from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.mixins import OrganizationScopedMixin
from apps.accounts.permissions import IsAnalystOrAdminOrReadOnly
from apps.integrations.models import DataSource

from ..models import EmployeeMatch, ReconciliationJob, ReconciliationResult
from ..serializers import (
    EmployeeMatchSerializer,
    ReconciliationJobSerializer,
    ReconciliationResultSerializer,
    ResolveIdentitiesSerializer,
    RunReconciliationSerializer,
)
from ..services.identity_resolution import resolve_identities
from ..services.reconciliation_engine import run_reconciliation


class ReconciliationJobViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    queryset = ReconciliationJob.objects.select_related("source_a", "source_b").all()
    serializer_class = ReconciliationJobSerializer
    permission_classes = [IsAnalystOrAdminOrReadOnly]
    filterset_fields = ["status"]

    @action(detail=False, methods=["post"], url_path="run")
    def run_job(self, request):
        """Trigger a cross-system reconciliation job between two data sources."""
        serializer = RunReconciliationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = self.get_organization()
        source_a = get_object_or_404(
            DataSource, id=serializer.validated_data["source_a"], organization=org
        )
        source_b = get_object_or_404(
            DataSource, id=serializer.validated_data["source_b"], organization=org
        )
        job = run_reconciliation(
            organization=org,
            source_a=source_a,
            source_b=source_b,
            actor=request.user,
            name=serializer.validated_data.get("name", ""),
            field_mapping=serializer.validated_data.get("field_mapping") or None,
        )
        return Response(ReconciliationJobSerializer(job).data, status=status.HTTP_201_CREATED)


class ReconciliationResultViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    queryset = ReconciliationResult.objects.select_related("job").all()
    serializer_class = ReconciliationResultSerializer
    permission_classes = [IsAnalystOrAdminOrReadOnly]
    http_method_names = ["get", "patch", "head", "options"]
    filterset_fields = ["job", "mismatch_type", "severity", "resolution_status"]
    search_fields = ["employee_identifier", "field_name"]


class EmployeeMatchViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    """View, review, and compute cross-system employee identity matches."""

    queryset = EmployeeMatch.objects.select_related("source_a", "source_b").all()
    serializer_class = EmployeeMatchSerializer
    permission_classes = [IsAnalystOrAdminOrReadOnly]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["match_type", "review_status", "source_a", "source_b"]
    search_fields = ["employee_identifier"]

    @action(detail=False, methods=["post"], url_path="resolve")
    def resolve(self, request):
        serializer = ResolveIdentitiesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = self.get_organization()
        source_a = get_object_or_404(
            DataSource, id=serializer.validated_data["source_a"], organization=org
        )
        source_b = get_object_or_404(
            DataSource, id=serializer.validated_data["source_b"], organization=org
        )
        summary = resolve_identities(
            org,
            source_a,
            source_b,
            match_fields=serializer.validated_data.get("match_fields"),
            actor=request.user,
        )
        return Response(summary, status=status.HTTP_200_OK)
