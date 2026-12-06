from django.db.models import Count
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.employees.models import Employee
from apps.integrations.models import AuditLog, DataSource, IntegrationExecution

from ..ai_service import GeminiInvestigationService
from ..models import (
    AIInvestigation,
    DataQualitySnapshot,
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
)
from ..services.scoring_engine import calculate_quality_scores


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
        sources = list(DataSource.objects.filter(organization=org))
        total_sources = len(sources)
        connected_sources = sum(
            1 for s in sources if s.connection_status == DataSource.ConnectionStatus.CONNECTED
        )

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
            {"type": mtype, "count": count} for mtype, count in mismatch_counts.items()
        ]

        latest_exec_by_source = {}
        last_successful_sync_at = None
        for ex in IntegrationExecution.objects.filter(organization=org).order_by(
            "data_source_id", "-created_at"
        ):
            if ex.data_source_id not in latest_exec_by_source:
                latest_exec_by_source[ex.data_source_id] = ex
            if ex.status == IntegrationExecution.Status.SUCCESS and ex.completed_at:
                if last_successful_sync_at is None or ex.completed_at > last_successful_sync_at:
                    last_successful_sync_at = ex.completed_at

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
                    "latest_execution_completed_at": (
                        latest_exec.completed_at if latest_exec else None
                    ),
                    "latest_records_processed": (
                        latest_exec.records_processed if latest_exec else 0
                    ),
                    "latest_error_message": latest_exec.error_message if latest_exec else "",
                }
            )

        latest_recon_job = (
            ReconciliationJob.objects.filter(
                organization=org, status=ReconciliationJob.Status.COMPLETED
            )
            .select_related("source_a", "source_b")
            .order_by("-completed_at")
            .first()
        )
        latest_reconciliation = (
            {
                "id": str(latest_recon_job.id),
                "name": latest_recon_job.name,
                "status": latest_recon_job.status,
                "source_a_name": latest_recon_job.source_a.name,
                "source_b_name": latest_recon_job.source_b.name,
                "total_compared": latest_recon_job.total_compared,
                "matched_count": latest_recon_job.matched_count,
                "mismatch_count": latest_recon_job.mismatch_count,
                "missing_in_a_count": latest_recon_job.missing_in_a_count,
                "missing_in_b_count": latest_recon_job.missing_in_b_count,
                "duplicate_count": latest_recon_job.duplicate_count,
                "completed_at": latest_recon_job.completed_at,
            }
            if latest_recon_job
            else None
        )

        investigations_qs = AIInvestigation.objects.filter(organization=org).order_by("-created_at")
        pending_investigations = investigations_qs.filter(
            status__in=[AIInvestigation.Status.PENDING, AIInvestigation.Status.AI_DISABLED]
        ).count()
        recent_investigations = [
            {
                "id": str(inv.id),
                "title": inv.title,
                "target_id": inv.target_id,
                "issue_type": inv.issue_type,
                "severity": inv.severity,
                "confidence": inv.confidence,
                "status": inv.status,
                "model_used": inv.model_used,
                "investigation_summary": inv.investigation_summary,
                "recommended_actions": inv.recommended_actions_json[:2],
                "created_at": inv.created_at,
            }
            for inv in investigations_qs[:4]
        ]

        snapshots = list(
            DataQualitySnapshot.objects.filter(organization=org).order_by("-recorded_at")[:14]
        )
        quality_history = [
            {
                "recorded_at": snap.recorded_at,
                "overall_score": snap.overall_score,
            }
            for snap in reversed(snapshots)
        ]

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
                    "slug": org.slug,
                    "industry": org.industry,
                    "plan_tier": org.plan_tier,
                    "is_synthetic_demo": org.industry
                    in ("SYNTHETIC_ENTERPRISE_DEMO", "SYNTHETIC_LOAD_TEST"),
                },
                "kpis": {
                    "total_employees": total_employees,
                    "connected_sources": connected_sources,
                    "total_sources": total_sources,
                    "validation_failures": validation_failures,
                    "critical_issues": severity_counts.get("CRITICAL", 0),
                    "reconciliation_mismatches": reconciliation_mismatches,
                    "pending_investigations": pending_investigations,
                    "data_quality_score": quality_breakdown["overall_score"],
                    "last_successful_sync_at": last_successful_sync_at,
                },
                "quality_breakdown": quality_breakdown,
                "validation_by_severity": validation_by_severity,
                "mismatches_by_type": mismatches_by_type,
                "latest_reconciliation": latest_reconciliation,
                "integration_health": integration_health,
                "recent_investigations": recent_investigations,
                "quality_history": quality_history,
                "recent_activities": recent_activities,
                "ai_enabled": GeminiInvestigationService.is_enabled(),
            }
        )
