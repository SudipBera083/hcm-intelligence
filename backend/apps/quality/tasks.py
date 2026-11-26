"""
Celery Tasks for Data Quality, Reconciliation, AI Investigations & PDF Reports (Day 4).
"""

from celery import shared_task

from apps.accounts.models import Organization
from apps.integrations.models import DataSource
from apps.integrations.tasks import _execute_tracked_task
from apps.integrations.webhooks import dispatch_webhook_event
from apps.quality.ai_service import (
    GeminiInvestigationService,
    gather_investigation_evidence,
)
from apps.quality.models import AIInvestigation, ReconciliationResult, ValidationRule
from apps.quality.pdf_reports import build_pdf_report
from apps.quality.services.reconciliation_engine import run_reconciliation
from apps.quality.services.validation_engine import run_validation_scan


@shared_task(bind=True, max_retries=3)
def task_run_validation_scan(
    self, task_run_id: str, organization_id: str, data_source_id: str | None = None
):
    def _run():
        org = Organization.objects.get(id=organization_id)
        ds = (
            DataSource.objects.get(id=data_source_id, organization=org)
            if data_source_id
            else None
        )
        summary = run_validation_scan(org, data_source=ds)
        critical_count = summary.get("by_severity", {}).get("CRITICAL", 0)
        if critical_count > 0:
            dispatch_webhook_event(
                org,
                "CRITICAL_VALIDATION_FAILURE",
                {
                    "records_scanned": summary["records_scanned"],
                    "critical_failures": critical_count,
                    "total_failures": summary["failures_found"],
                },
            )
        return summary

    return _execute_tracked_task(self, task_run_id, _run)


@shared_task(bind=True, max_retries=3)
def task_run_reconciliation(
    self,
    task_run_id: str,
    organization_id: str,
    source_a_id: str,
    source_b_id: str,
    name: str = "",
):
    def _run():
        org = Organization.objects.get(id=organization_id)
        src_a = DataSource.objects.get(id=source_a_id, organization=org)
        src_b = DataSource.objects.get(id=source_b_id, organization=org)
        job = run_reconciliation(org, src_a, src_b, name=name)
        critical_count = ReconciliationResult.objects.filter(
            job=job, severity=ValidationRule.Severity.CRITICAL
        ).count()
        if critical_count > 0:
            dispatch_webhook_event(
                org,
                "CRITICAL_RECONCILIATION_MISMATCH",
                {
                    "job_id": str(job.id),
                    "job_name": job.name,
                    "critical_mismatches": critical_count,
                    "total_compared": job.total_compared,
                },
            )
        return {
            "job_id": str(job.id),
            "total_compared": job.total_compared,
            "mismatch_count": job.mismatch_count,
        }

    return _execute_tracked_task(self, task_run_id, _run)


@shared_task(bind=True, max_retries=3)
def task_run_ai_investigation(
    self,
    task_run_id: str,
    organization_id: str,
    title: str,
    target_type: str = "GENERAL",
    target_id: str = "",
    issue_type: str = "GENERAL",
    prompt_summary: str = "",
):
    def _run():
        org = Organization.objects.get(id=organization_id)
        evidence = gather_investigation_evidence(org, target_type, target_id)
        evidence["organization"] = org.name
        evidence["prompt_summary"] = prompt_summary
        analysis = GeminiInvestigationService.analyze_issue(
            title, evidence, issue_type=issue_type
        )
        inv = AIInvestigation.objects.create(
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
        )
        dispatch_webhook_event(
            org,
            "AI_INVESTIGATION_COMPLETED",
            {
                "investigation_id": str(inv.id),
                "issue_type": inv.issue_type,
                "severity": inv.severity,
                "status": inv.status,
            },
        )
        return {"investigation_id": str(inv.id), "status": inv.status}

    return _execute_tracked_task(self, task_run_id, _run)


@shared_task(bind=True, max_retries=3)
def task_generate_pdf_report(
    self, task_run_id: str, organization_id: str, report_type: str
):
    def _run():
        org = Organization.objects.get(id=organization_id)
        pdf_bytes = build_pdf_report(org, report_type)
        return {"report_type": report_type, "byte_size": len(pdf_bytes)}

    return _execute_tracked_task(self, task_run_id, _run)
