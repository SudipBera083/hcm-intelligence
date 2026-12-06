from rest_framework import permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.mixins import OrganizationScopedMixin
from apps.accounts.permissions import IsOrganizationAdminOrReadOnly

from ..models import DataDriftRecord, IntegrationSLAPolicy
from ..serializers import DataDriftRecordSerializer, IntegrationSLAPolicySerializer
from ..services.analytics_engine import get_executive_analytics


class DataDriftRecordViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    """Historical cross-system HR data drift records."""

    queryset = DataDriftRecord.objects.select_related("source_a", "source_b").all()
    serializer_class = DataDriftRecordSerializer
    filterset_fields = ["status", "severity", "affected_field"]
    search_fields = ["employee_identifier", "affected_field"]


class IntegrationSLAPolicyViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    """Configure integration SLA thresholds (Admin-only mutations)."""

    queryset = IntegrationSLAPolicy.objects.select_related("data_source").all()
    serializer_class = IntegrationSLAPolicySerializer
    permission_classes = [IsOrganizationAdminOrReadOnly]
    filterset_fields = ["is_active"]


class ExecutiveAnalyticsView(APIView):
    """Enterprise analytics endpoint for quality, drift, SLA, root cause, and risk scoring."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        if not user.organization_id:
            return Response(
                {"detail": "User is not assigned to an organization."},
                status=status.HTTP_403_FORBIDDEN,
            )
        payload = get_executive_analytics(
            user.organization,
            data_source_id=request.query_params.get("data_source"),
            start_date=request.query_params.get("start_date"),
            end_date=request.query_params.get("end_date"),
        )
        return Response(payload)
