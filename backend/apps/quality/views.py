import csv

from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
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
from apps.integrations.models import AuditLog, DataSource, IntegrationExecution

from .ai_service import GeminiInvestigationService, gather_investigation_evidence
from .pdf_reports import build_pdf_report
from .models import (
    AIInvestigation,
    DataDriftRecord,
    EmployeeMatch,
    IntegrationSLAPolicy,
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)
from .serializers import (
    AIInvestigationSerializer,
    DataDriftRecordSerializer,
    EmployeeMatchSerializer,
    IntegrationSLAPolicySerializer,
    ReconciliationJobSerializer,
    ReconciliationResultSerializer,
    ResolveIdentitiesSerializer,
    RunReconciliationSerializer,
    RunValidationScanSerializer,
    ValidationResultSerializer,
    ValidationRuleSerializer,
)
from .services.analytics_engine import get_executive_analytics
from .services.identity_resolution import resolve_identities
from .services.reconciliation_engine import run_reconciliation
from .services.scoring_engine import calculate_quality_scores
from .services.validation_engine import run_validation_scan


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
        data_source = (
            get_object_or_404(DataSource, id=ds_id, organization=org) if ds_id else None
        )
        summary = run_validation_scan(org, data_source=data_source, actor=request.user)
        return Response(summary, status=status.HTTP_200_OK)


class ValidationResultViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    queryset = ValidationResult.objects.select_related("rule", "data_source").all()
    serializer_class = ValidationResultSerializer
    http_method_names = ["get", "patch", "head", "options"]
    filterset_fields = ["severity", "status", "data_source", "rule"]
    search_fields = ["employee_identifier", "error_description", "field_name"]


class ReconciliationJobViewSet(OrganizationScopedMixin, viewsets.ReadOnlyModelViewSet):
    queryset = ReconciliationJob.objects.select_related("source_a", "source_b").all()
    serializer_class = ReconciliationJobSerializer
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
        return Response(
            ReconciliationJobSerializer(job).data, status=status.HTTP_201_CREATED
        )


class ReconciliationResultViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    queryset = ReconciliationResult.objects.select_related("job").all()
    serializer_class = ReconciliationResultSerializer
    http_method_names = ["get", "patch", "head", "options"]
    filterset_fields = ["job", "mismatch_type", "severity", "resolution_status"]
    search_fields = ["employee_identifier", "field_name"]


class EmployeeMatchViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    """View, review, and compute cross-system employee identity matches."""

    queryset = EmployeeMatch.objects.select_related("source_a", "source_b").all()
    serializer_class = EmployeeMatchSerializer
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


class AIInvestigationViewSet(OrganizationScopedMixin, viewsets.ModelViewSet):
    queryset = AIInvestigation.objects.select_related("requested_by").all()
    serializer_class = AIInvestigationSerializer
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["target_type", "status"]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = self.get_organization()

        title = serializer.validated_data["title"]
        target_type = serializer.validated_data.get(
            "target_type", AIInvestigation.TargetType.GENERAL
        )
        target_id = serializer.validated_data.get("target_id", "")
        issue_type = serializer.validated_data.get(
            "issue_type", AIInvestigation.IssueType.GENERAL
        )
        prompt_summary = serializer.validated_data.get("prompt_summary", "")

        evidence = gather_investigation_evidence(org, target_type, target_id)
        evidence["organization"] = org.name
        evidence["prompt_summary"] = prompt_summary

        analysis = GeminiInvestigationService.analyze_issue(
            title, evidence, issue_type=issue_type
        )
        investigation = AIInvestigation.objects.create(
            organization=org,
            title=title,
            target_type=target_type,
            target_id=target_id,
            issue_type=analysis["issue_type"],
            severity=analysis["severity"],
            confidence=analysis["confidence"],
            prompt_summary=prompt_summary,
            investigation_summary=analysis["investigation_summary"],
            status=analysis["status"],
            model_used=analysis["model_used"],
            confirmed_facts_json=analysis["confirmed_facts"],
            possible_causes_json=analysis["possible_causes"],
            evidence_references_json=analysis["evidence_references"],
            recommended_actions_json=analysis["recommended_actions"],
            technical_report_markdown=analysis["technical_report_markdown"],
            requested_by=request.user,
        )
        return Response(
            AIInvestigationSerializer(investigation).data,
            status=status.HTTP_201_CREATED,
        )


class DashboardSummaryView(APIView):
    """Aggregated enterprise dashboard metrics & 4-pillar quality score."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        if not user.organization_id:
            return Response(
                {"detail": "User is not assigned to an organization."},
                status=status.HTTP_403_FORBIDDEN,
            )

        org = user.organization
        total_employees = Employee.objects.filter(organization=org).count()
        sources = DataSource.objects.filter(organization=org)
        total_sources = sources.count()
        connected_sources = sources.filter(
            connection_status=DataSource.ConnectionStatus.CONNECTED
        ).count()

        open_validations = ValidationResult.objects.filter(
            organization=org, status=ValidationResult.Status.OPEN
        )
        validation_failures = open_validations.count()

        open_mismatches = ReconciliationResult.objects.filter(
            organization=org,
            resolution_status__in=[
                ReconciliationResult.ResolutionStatus.OPEN,
                ReconciliationResult.ResolutionStatus.INVESTIGATING,
            ],
        )
        reconciliation_mismatches = open_mismatches.count()

        quality_breakdown = calculate_quality_scores(org)

        severity_counts = {
            row["severity"]: row["count"]
            for row in open_validations.values("severity").annotate(count=Count("id"))
        }
        validation_by_severity = [
            {"severity": sev, "count": severity_counts.get(sev, 0)}
            for sev in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
        ]

        mismatch_counts = {
            row["mismatch_type"]: row["count"]
            for row in open_mismatches.values("mismatch_type").annotate(count=Count("id"))
        }
        mismatches_by_type = [
            {"type": mtype, "count": count}
            for mtype, count in mismatch_counts.items()
        ]

        latest_exec_by_source = {}
        for ex in (
            IntegrationExecution.objects.filter(organization=org)
            .order_by("data_source_id", "-created_at")
        ):
            if ex.data_source_id not in latest_exec_by_source:
                latest_exec_by_source[ex.data_source_id] = ex

        integration_health = []
        for src in sources:
            latest_exec = latest_exec_by_source.get(src.id)
            integration_health.append(
                {
                    "id": str(src.id),
                    "name": src.name,
                    "source_type": src.source_type,
                    "connection_status": src.connection_status,
                    "last_synced_at": src.last_synced_at,
                    "latest_execution_status": latest_exec.status if latest_exec else None,
                    "latest_records_processed": (
                        latest_exec.records_processed if latest_exec else 0
                    ),
                }
            )

        recent_logs = AuditLog.objects.filter(organization=org).select_related("actor")[:8]
        recent_activities = [
            {
                "id": str(log.id),
                "action": log.action,
                "resource_type": log.resource_type,
                "resource_id": log.resource_id,
                "actor": log.actor.username if log.actor else "system",
                "details": log.details_json,
                "created_at": log.created_at,
            }
            for log in recent_logs
        ]

        return Response(
            {
                "organization": {
                    "id": str(org.id),
                    "name": org.name,
                    "plan_tier": org.plan_tier,
                },
                "kpis": {
                    "total_employees": total_employees,
                    "connected_sources": connected_sources,
                    "total_sources": total_sources,
                    "validation_failures": validation_failures,
                    "reconciliation_mismatches": reconciliation_mismatches,
                    "data_quality_score": quality_breakdown["overall_score"],
                },
                "quality_breakdown": quality_breakdown,
                "validation_by_severity": validation_by_severity,
                "mismatches_by_type": mismatches_by_type,
                "integration_health": integration_health,
                "recent_activities": recent_activities,
                "ai_enabled": GeminiInvestigationService.is_enabled(),
            }
        )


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
        response = HttpResponse(content_type="text/csv")

        if report_type == "employees":
            response["Content-Disposition"] = 'attachment; filename="employees_report.csv"'
            writer = csv.writer(response)
            writer.writerow([
                "External ID", "Employee Number", "Full Name", "Email",
                "Department", "Employment Status", "Hire Date", "Effective Date",
                "Salary", "Currency", "Data Source",
            ])
            for e in (
                Employee.objects.filter(organization=org)
                .select_related("data_source")
                .iterator(chunk_size=1000)
            ):
                writer.writerow([
                    e.external_record_id, e.employee_number, e.full_name, e.email,
                    e.department, e.employment_status, e.hire_date or "",
                    e.effective_date or "", e.salary_amount or "", e.salary_currency,
                    e.data_source.name,
                ])
        elif report_type == "validations":
            response["Content-Disposition"] = 'attachment; filename="validations_report.csv"'
            writer = csv.writer(response)
            writer.writerow([
                "Employee Identifier", "Rule Code", "Rule Name", "Severity",
                "Field", "Actual Value", "Description", "Source", "Status", "Detected At",
            ])
            for v in ValidationResult.objects.filter(organization=org).select_related("rule", "data_source"):
                writer.writerow([
                    v.employee_identifier, v.rule.rule_code, v.rule.name, v.severity,
                    v.field_name, v.actual_value, v.error_description,
                    v.data_source.name, v.status, v.detected_at.isoformat(),
                ])
        elif report_type == "reconciliations":
            response["Content-Disposition"] = 'attachment; filename="reconciliations_report.csv"'
            writer = csv.writer(response)
            writer.writerow([
                "Job Name", "Employee Identifier", "Mismatch Type", "Field",
                "Source A Value", "Source B Value", "Severity", "Resolution Status", "Created At",
            ])
            for r in ReconciliationResult.objects.filter(organization=org).select_related("job"):
                writer.writerow([
                    r.job.name, r.employee_identifier, r.mismatch_type, r.field_name,
                    r.source_a_value, r.source_b_value, r.severity,
                    r.resolution_status, r.created_at.isoformat(),
                ])
        elif report_type == "executions":
            response["Content-Disposition"] = 'attachment; filename="executions_report.csv"'
            writer = csv.writer(response)
            writer.writerow([
                "Execution ID", "Data Source", "Status", "Started At", "Completed At",
                "Duration (ms)", "Records Processed", "Records Failed", "Retry Count", "Error Message",
            ])
            for ex in IntegrationExecution.objects.filter(organization=org).select_related("data_source"):
                writer.writerow([
                    str(ex.id), ex.data_source.name, ex.status,
                    ex.started_at.isoformat() if ex.started_at else "",
                    ex.completed_at.isoformat() if ex.completed_at else "",
                    ex.duration_ms, ex.records_processed, ex.records_failed,
                    ex.retry_count, ex.error_message,
                ])
        else:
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
