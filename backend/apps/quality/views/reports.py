from django.http import HttpResponse
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.integrations.models import AuditLog

from ..pdf_reports import build_pdf_report
from ..services.export_service import build_csv_export_response


class ReportExportView(APIView):
    """Export organization-scoped CSV reports for employees, validations, reconciliations, and executions."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, report_type: str):
        user = request.user
        if not user.organization_id:
            return Response(
                {"detail": "User is not assigned to an organization."},
                status=status.HTTP_403_FORBIDDEN,
            )
        org = user.organization
        try:
            response = build_csv_export_response(org, report_type)
        except ValueError:
            return Response(
                {"detail": "Unsupported report type."},
                status=status.HTTP_404_NOT_FOUND,
            )

        AuditLog.objects.create(
            organization=org,
            actor=user,
            action="REPORT_EXPORTED",
            resource_type="Report",
            resource_id=report_type,
        )
        return response


class ReportPDFExportView(APIView):
    """Generate and download real database-backed PDF reports."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, report_type: str):
        user = request.user
        if not user.organization_id:
            return Response(
                {"detail": "User is not assigned to an organization."},
                status=status.HTTP_403_FORBIDDEN,
            )
        org = user.organization
        try:
            pdf_bytes = build_pdf_report(org, report_type)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)

        AuditLog.objects.create(
            organization=org,
            actor=user,
            action="PDF_REPORT_EXPORTED",
            resource_type="Report",
            resource_id=report_type,
        )
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{report_type}_report.pdf"'
        return response
