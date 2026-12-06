from django.db.models import Count, Q
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.employees.models import Employee
from apps.integrations.models import (
    AuditLog,
    BackgroundTaskRun,
    DataSource,
    IntegrationExecution,
)
from apps.integrations.services.task_execution import ACTIVE_TASK_STATUSES

from ..ai_service import GeminiInvestigationService
from ..models import (
    AIInvestigation,
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)
from ..services.scoring_engine import calculate_quality_scores


def _compute_stage_statuses(
    *,
    sources: list[DataSource],
    latest_exec_by_source: dict,
    active_sync_tasks: list[BackgroundTaskRun],
    latest_sync_task: BackgroundTaskRun | None,
    has_validation_run: bool,
    open_failures: int,
    latest_job: ReconciliationJob | None,
    active_recon_job: ReconciliationJob | None,
    investigations: list[AIInvestigation],
    latest_report_log: AuditLog | None,
) -> dict[str, str]:
    """Derive persisted workflow stage statuses strictly from database state."""
    # 1. Data Sources
    if not sources:
        ds_status = "NOT_STARTED"
    elif any(
        s.connection_status
        in (DataSource.ConnectionStatus.ERROR, DataSource.ConnectionStatus.DISCONNECTED)
        for s in sources
    ):
        ds_status = "NEEDS_ATTENTION"
    else:
        ds_status = "COMPLETED"

    # 2. Synchronization
    if active_sync_tasks:
        sync_status = "RUNNING"
    elif not latest_exec_by_source and not latest_sync_task:
        sync_status = "NOT_STARTED"
    elif any(
        ex.status == IntegrationExecution.Status.FAILED for ex in latest_exec_by_source.values()
    ) or (
        latest_sync_task is not None
        and latest_sync_task.status == BackgroundTaskRun.Status.FAILED
        and not latest_exec_by_source
    ):
        sync_status = "FAILED"
    elif sources and all(
        str(s.id) in latest_exec_by_source
        and latest_exec_by_source[str(s.id)].status == IntegrationExecution.Status.SUCCESS
        for s in sources
    ):
        sync_status = "COMPLETED"
    else:
        sync_status = "NEEDS_ATTENTION"

    # 3. Validation
    if not has_validation_run:
        val_status = "NOT_STARTED"
    elif open_failures > 0:
        val_status = "NEEDS_ATTENTION"
    else:
        val_status = "COMPLETED"

    # 4. Reconciliation
    if active_recon_job is not None:
        recon_status = "RUNNING"
    elif latest_job is None:
        recon_status = "NOT_STARTED"
    elif latest_job.status == ReconciliationJob.Status.FAILED:
        recon_status = "FAILED"
    elif (
        latest_job.mismatch_count > 0
        or latest_job.missing_in_a_count > 0
        or latest_job.missing_in_b_count > 0
        or latest_job.duplicate_count > 0
    ):
        recon_status = "NEEDS_ATTENTION"
    else:
        recon_status = "COMPLETED"

    # 5. Investigation
    if not investigations:
        inv_status = "NOT_STARTED"
    elif any(inv.status == "FAILED" for inv in investigations):
        inv_status = "FAILED"
    elif any(inv.status == "PENDING" for inv in investigations):
        inv_status = "RUNNING"
    else:
        inv_status = "COMPLETED"

    # 6. Reporting
    rep_status = "COMPLETED" if latest_report_log is not None else "NOT_STARTED"

    return {
        "data_sources": ds_status,
        "synchronization": sync_status,
        "validation": val_status,
        "reconciliation": recon_status,
        "investigation": inv_status,
        "reporting": rep_status,
    }


class DemoWorkflowStatusView(APIView):
    """Persisted end-to-end enterprise demo workflow state for /demo."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        if not user.organization_id:
            return Response(
                {"detail": "User is not assigned to an organization."},
                status=status.HTTP_403_FORBIDDEN,
            )

        org = user.organization
        sources = list(
            DataSource.objects.filter(organization=org)
            .annotate(employee_count=Count("employees", distinct=True))
            .order_by("name", "id")
        )
        total_employees = Employee.objects.filter(organization=org).count()
        scores = calculate_quality_scores(org)

        # Latest execution per source
        latest_exec_by_source: dict[str, IntegrationExecution] = {}
        for ex in (
            IntegrationExecution.objects.filter(organization=org)
            .select_related("data_source")
            .order_by("-created_at")[:25]
        ):
            sid = str(ex.data_source_id)
            if sid not in latest_exec_by_source:
                latest_exec_by_source[sid] = ex

        sync_tasks = list(
            BackgroundTaskRun.objects.filter(
                organization=org, task_name="sync_data_source"
            ).order_by("-created_at")[:10]
        )
        active_sync_tasks = [t for t in sync_tasks if t.status in ACTIVE_TASK_STATUSES]
        latest_sync_task = sync_tasks[0] if sync_tasks else None

        # Validation breakdown
        open_val_qs = ValidationResult.objects.filter(
            organization=org, status=ValidationResult.Status.OPEN
        )
        sev_counts = {
            row["severity"]: row["count"]
            for row in open_val_qs.values("severity").annotate(count=Count("id"))
        }
        open_failures = sum(sev_counts.values())
        last_val_log = (
            AuditLog.objects.filter(organization=org, action="VALIDATION_SCAN_COMPLETED")
            .order_by("-created_at")
            .first()
        )
        has_validation_run = (
            last_val_log is not None or ValidationResult.objects.filter(organization=org).exists()
        )
        top_rules = [
            {
                "rule_code": r.rule_code,
                "name": r.name,
                "severity": r.severity,
                "open_count": r.open_failure_count,
            }
            for r in ValidationRule.objects.filter(organization=org, is_active=True)
            .annotate(
                open_failure_count=Count(
                    "results",
                    filter=Q(results__status=ValidationResult.Status.OPEN),
                    distinct=True,
                )
            )
            .filter(open_failure_count__gt=0)
            .order_by("-open_failure_count", "rule_code")[:6]
        ]

        # Reconciliation summary
        latest_job = (
            ReconciliationJob.objects.filter(organization=org)
            .select_related("source_a", "source_b")
            .order_by("-created_at")
            .first()
        )
        active_recon_job = (
            ReconciliationJob.objects.filter(
                organization=org,
                status__in=[
                    ReconciliationJob.Status.PENDING,
                    ReconciliationJob.Status.RUNNING,
                ],
            )
            .order_by("-created_at")
            .first()
        )
        open_mismatches = ReconciliationResult.objects.filter(
            organization=org,
            resolution_status=ReconciliationResult.ResolutionStatus.OPEN,
        ).count()

        # AI investigations
        investigations = list(
            AIInvestigation.objects.filter(organization=org).order_by("-created_at")[:6]
        )
        total_investigations = AIInvestigation.objects.filter(organization=org).count()
        pending_investigations = AIInvestigation.objects.filter(
            organization=org, status="PENDING"
        ).count()

        # Sample real evidence targets for 1-click AI investigation
        sample_targets: list[dict] = []
        top_recon = (
            ReconciliationResult.objects.filter(
                organization=org,
                resolution_status=ReconciliationResult.ResolutionStatus.OPEN,
            )
            .order_by("severity", "-created_at")
            .first()
        )
        if top_recon:
            sample_targets.append(
                {
                    "label": f"{top_recon.employee_identifier} ({top_recon.mismatch_type})",
                    "target_type": AIInvestigation.TargetType.RECONCILIATION_RESULT,
                    "target_id": top_recon.employee_identifier,
                    "issue_type": (
                        top_recon.mismatch_type
                        if top_recon.mismatch_type in dict(AIInvestigation.IssueType.choices)
                        else "GENERAL"
                    ),
                    "title": f"Investigate {top_recon.mismatch_type} for {top_recon.employee_identifier}",
                }
            )
        top_val = open_val_qs.select_related("rule").order_by("severity", "-created_at").first()
        if top_val and all(t["target_id"] != top_val.employee_identifier for t in sample_targets):
            sample_targets.append(
                {
                    "label": f"{top_val.employee_identifier} ({top_val.rule.rule_code})",
                    "target_type": AIInvestigation.TargetType.VALIDATION_RESULT,
                    "target_id": top_val.employee_identifier,
                    "issue_type": "INVALID_EMPLOYEE_INFO",
                    "title": f"Investigate {top_val.rule.rule_code} violation for {top_val.employee_identifier}",
                }
            )

        # Latest report audit log
        latest_report_log = (
            AuditLog.objects.filter(
                organization=org,
                action__in=["REPORT_EXPORTED", "PDF_REPORT_EXPORTED"],
            )
            .order_by("-created_at")
            .first()
        )

        statuses = _compute_stage_statuses(
            sources=sources,
            latest_exec_by_source=latest_exec_by_source,
            active_sync_tasks=active_sync_tasks,
            latest_sync_task=latest_sync_task,
            has_validation_run=has_validation_run,
            open_failures=open_failures,
            latest_job=latest_job,
            active_recon_job=active_recon_job,
            investigations=investigations,
            latest_report_log=latest_report_log,
        )

        last_sync_at = max(
            (ex.completed_at for ex in latest_exec_by_source.values() if ex.completed_at),
            default=None,
        )

        return Response(
            {
                "organization": {
                    "id": str(org.id),
                    "name": org.name,
                    "slug": org.slug,
                    "industry": org.industry,
                    "plan": org.plan_tier,
                    "is_synthetic_demo": org.industry
                    in ("SYNTHETIC_ENTERPRISE_DEMO", "SYNTHETIC_LOAD_TEST"),
                },
                "safety": {
                    "ai_enabled": GeminiInvestigationService.is_enabled(),
                    "live_oracle_allowed": False,
                },
                "summary": {
                    "total_employees": total_employees,
                    "connected_sources": len(sources),
                    "overall_quality_score": scores["overall_score"],
                    "four_dimensions": {
                        "completeness": scores["completeness"],
                        "validity": scores["validity"],
                        "uniqueness": scores["uniqueness"],
                        "consistency": scores["consistency"],
                    },
                    "open_failures": open_failures,
                    "open_mismatches": open_mismatches,
                    "total_investigations": total_investigations,
                    "pending_investigations": pending_investigations,
                },
                "stages": {
                    "data_sources": {
                        "status": statuses["data_sources"],
                        "last_executed_at": None,
                        "count": len(sources),
                    },
                    "synchronization": {
                        "status": statuses["synchronization"],
                        "last_executed_at": last_sync_at,
                        "active_task_count": len(active_sync_tasks),
                    },
                    "validation": {
                        "status": statuses["validation"],
                        "last_executed_at": last_val_log.created_at if last_val_log else None,
                        "open_failures": open_failures,
                    },
                    "reconciliation": {
                        "status": statuses["reconciliation"],
                        "last_executed_at": latest_job.completed_at if latest_job else None,
                        "mismatch_count": latest_job.mismatch_count if latest_job else 0,
                    },
                    "investigation": {
                        "status": statuses["investigation"],
                        "last_executed_at": (
                            investigations[0].created_at if investigations else None
                        ),
                        "total_count": total_investigations,
                    },
                    "reporting": {
                        "status": statuses["reporting"],
                        "last_executed_at": (
                            latest_report_log.created_at if latest_report_log else None
                        ),
                        "last_report_type": (
                            latest_report_log.resource_id if latest_report_log else None
                        ),
                    },
                },
                "sources": [
                    {
                        "id": str(s.id),
                        "name": s.name,
                        "source_type": s.source_type,
                        "connection_status": s.connection_status,
                        "is_active": s.is_active,
                        "employee_count": s.employee_count,
                        "last_synced_at": s.last_synced_at,
                        "is_synthetic": bool((s.config_json or {}).get("synthetic_demo")),
                        "latest_execution": (
                            {
                                "id": str(latest_exec_by_source[str(s.id)].id),
                                "status": latest_exec_by_source[str(s.id)].status,
                                "records_processed": latest_exec_by_source[
                                    str(s.id)
                                ].records_processed,
                                "records_created": latest_exec_by_source[str(s.id)].records_created,
                                "records_updated": latest_exec_by_source[str(s.id)].records_updated,
                                "records_unchanged": latest_exec_by_source[
                                    str(s.id)
                                ].records_unchanged,
                                "duration_ms": latest_exec_by_source[str(s.id)].duration_ms,
                                "error_message": latest_exec_by_source[str(s.id)].error_message,
                                "completed_at": latest_exec_by_source[str(s.id)].completed_at,
                            }
                            if str(s.id) in latest_exec_by_source
                            else None
                        ),
                    }
                    for s in sources
                ],
                "sync_tasks": [
                    {
                        "id": str(t.id),
                        "task_name": t.task_name,
                        "status": t.status,
                        "retries": t.retry_count,
                        "error_message": t.error_message,
                        "created_at": t.created_at,
                        "completed_at": t.completed_at,
                    }
                    for t in sync_tasks[:4]
                ],
                "validation_breakdown": {
                    "total_evaluated": total_employees,
                    "open_failures": open_failures,
                    "by_severity": [{"severity": k, "count": v} for k, v in sev_counts.items()],
                    "top_rules": top_rules,
                },
                "latest_reconciliation": (
                    {
                        "id": str(latest_job.id),
                        "name": latest_job.name,
                        "status": latest_job.status,
                        "source_a_id": str(latest_job.source_a_id),
                        "source_a_name": latest_job.source_a.name,
                        "source_b_id": str(latest_job.source_b_id),
                        "source_b_name": latest_job.source_b.name,
                        "total_employees_compared": latest_job.total_compared,
                        "matched_count": latest_job.matched_count,
                        "mismatch_count": latest_job.mismatch_count,
                        "missing_in_source_b": latest_job.missing_in_b_count,
                        "missing_in_source_a": latest_job.missing_in_a_count,
                        "duplicate_count": latest_job.duplicate_count,
                        "completed_at": latest_job.completed_at,
                    }
                    if latest_job
                    else None
                ),
                "recent_investigations": [
                    {
                        "id": str(inv.id),
                        "title": inv.title,
                        "target_type": inv.target_type,
                        "target_id": inv.target_id,
                        "issue_type": inv.issue_type,
                        "severity": inv.severity,
                        "status": inv.status,
                        "model_used": inv.model_used,
                        "used_fallback": (
                            inv.model_used == "deterministic-evidence-analyzer"
                            or inv.status == "FALLBACK_COMPLETED"
                        ),
                        "investigation_summary": inv.investigation_summary,
                        "evidence_references": inv.evidence_references_json,
                        "recommended_actions": inv.recommended_actions_json,
                        "created_at": inv.created_at,
                    }
                    for inv in investigations
                ],
                "sample_targets": sample_targets,
            },
            status=status.HTTP_200_OK,
        )
