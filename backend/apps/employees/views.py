from django.db.models import Count, Q
from rest_framework import viewsets

from apps.accounts.mixins import OrganizationScopedMixin
from apps.quality.models import ValidationResult

from .models import Employee
from .serializers import EmployeeDetailSerializer, EmployeeListSerializer


class EmployeeViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    """Browse, search, and filter normalized employee records across data sources."""

    queryset = Employee.objects.select_related("data_source").all()
    filterset_fields = ["data_source", "employment_status", "department"]
    search_fields = ["employee_number", "external_record_id", "full_name", "email", "department"]
    ordering_fields = ["employee_number", "full_name", "hire_date", "salary_amount", "synced_at"]

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .annotate(
                open_validation_issues=Count(
                    "validation_results",
                    filter=Q(validation_results__status=ValidationResult.Status.OPEN),
                    distinct=True,
                )
            )
            .order_by("employee_number", "id")
        )
        if self.action == "retrieve":
            qs = qs.prefetch_related("assignments", "validation_results__rule")
        return qs

    def get_serializer_class(self):
        if self.action == "retrieve":
            return EmployeeDetailSerializer
        return EmployeeListSerializer
