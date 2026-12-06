from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.mixins import OrganizationScopedMixin
from apps.accounts.permissions import IsAnalystOrAdminOrReadOnly
from apps.integrations.models import DataSource

from ..models import ValidationResult, ValidationRule
from ..serializers import (
    RunValidationScanSerializer,
    ValidationResultSerializer,
    ValidationRuleSerializer,
)
from ..services.validation_engine import run_validation_scan


class ValidationRuleViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    queryset = ValidationRule.objects.all()
    serializer_class = ValidationRuleSerializer
    permission_classes = [IsAnalystOrAdminOrReadOnly]
    filterset_fields = ["category", "severity", "is_active"]
    search_fields = ["rule_code", "name", "target_field"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .annotate(
                open_failure_count=Count(
                    "results",
                    filter=Q(results__status=ValidationResult.Status.OPEN),
                    distinct=True,
                )
            )
            .order_by("rule_code", "id")
        )

    @action(detail=False, methods=["post"], url_path="run-scan")
    def run_scan(self, request):
        """Execute active validation rules across organization employees."""
        serializer = RunValidationScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = self.get_organization()
        ds_id = serializer.validated_data.get("data_source")
        data_source = get_object_or_404(DataSource, id=ds_id, organization=org) if ds_id else None
        summary = run_validation_scan(org, data_source=data_source, actor=request.user)
        return Response(summary, status=status.HTTP_200_OK)


class ValidationResultViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    queryset = ValidationResult.objects.select_related("rule", "data_source").all()
    serializer_class = ValidationResultSerializer
    permission_classes = [IsAnalystOrAdminOrReadOnly]
    http_method_names = ["get", "patch", "head", "options"]
    filterset_fields = ["severity", "status", "data_source", "rule"]
    search_fields = ["employee_identifier", "error_description", "field_name"]
