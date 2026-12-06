"""
PDF Report Generation Engine (Day 4).

Generates real, database-backed PDF reports using ReportLab for:
1. Executive Data Quality Report (executive-quality)
2. Reconciliation Report (reconciliation)
3. Validation Audit Report (validation)
4. Integration Health Report (integration-health)
5. AI Investigation Report (ai-investigation)
"""

from io import BytesIO

from django.db.models import Count
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.employees.models import Employee
from apps.integrations.models import DataSource, IntegrationExecution
from apps.quality.models import (
    AIInvestigation,
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
)
from apps.quality.services.scoring_engine import calculate_quality_scores

REPORT_TITLES = {
    "executive-quality": "Executive Data Quality Report",
    "reconciliation": "Cross-System Reconciliation Report",
    "validation": "Validation Audit Report",
    "integration-health": "Integration Health Report",
    "ai-investigation": "AI Investigation Report",
}


def _styled_table(rows: list[list[str]], col_widths=None) -> Table:
    tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4f46e5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return tbl


def build_pdf_report(organization, report_type: str) -> bytes:
    if report_type not in REPORT_TITLES:
        raise ValueError(f"Unsupported PDF report type: {report_type}")

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter, leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40
    )
    styles = getSampleStyleSheet()
    h1 = styles["Heading1"]
    h2 = styles["Heading2"]
    body = ParagraphStyle("BodySmall", parent=styles["Normal"], fontSize=9, leading=13)

    sources = list(DataSource.objects.filter(organization=organization))
    source_names = ", ".join(s.name for s in sources) or "None configured"
    scores = calculate_quality_scores(organization)
    total_employees = Employee.objects.filter(organization=organization).count()

    story = [
        Paragraph(f"HCM Intelligence — {REPORT_TITLES[report_type]}", h1),
        Paragraph(
            f"<b>Organization:</b> {organization.name} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Generated:</b> {timezone.now():%Y-%m-%d %H:%M UTC}",
            body,
        ),
        Paragraph(f"<b>Connected Data Sources:</b> {source_names}", body),
        Spacer(1, 12),
    ]

    if report_type == "executive-quality":
        story.append(Paragraph("Data Quality Summary", h2))
        story.append(
            _styled_table(
                [
                    ["Metric", "Value"],
                    ["Total Employee Records", str(total_employees)],
                    ["Overall Quality Score", f"{scores['overall_score']}%"],
                    ["Completeness (25%)", f"{scores['completeness']}%"],
                    ["Validity (30%)", f"{scores['validity']}%"],
                    ["Uniqueness (20%)", f"{scores['uniqueness']}%"],
                    ["Consistency (25%)", f"{scores['consistency']}%"],
                ],
                col_widths=[240, 260],
            )
        )
        story.append(Spacer(1, 12))
        sev_rows = [["Severity", "Open Count"]]
        for row in (
            ValidationResult.objects.filter(organization=organization, status="OPEN")
            .values("severity")
            .annotate(count=Count("id"))
        ):
            sev_rows.append([row["severity"], str(row["count"])])
        if len(sev_rows) > 1:
            story.append(Paragraph("Open Validation Severity Breakdown", h2))
            story.append(_styled_table(sev_rows, col_widths=[240, 260]))

        critical_rows = [["Employee", "Rule", "Field", "Description"]]
        for v in (
            ValidationResult.objects.filter(
                organization=organization,
                status="OPEN",
                severity__in=["CRITICAL", "HIGH"],
            )
            .select_related("rule")
            .order_by("severity", "employee_identifier")[:10]
        ):
            critical_rows.append(
                [
                    v.employee_identifier,
                    v.rule.rule_code,
                    v.field_name or "-",
                    v.error_description[:60],
                ]
            )
        if len(critical_rows) > 1:
            story.append(Spacer(1, 10))
            story.append(Paragraph("Top Critical & High Validation Findings", h2))
            story.append(_styled_table(critical_rows, col_widths=[90, 65, 95, 250]))

        latest_job = (
            ReconciliationJob.objects.filter(
                organization=organization, status=ReconciliationJob.Status.COMPLETED
            )
            .select_related("source_a", "source_b")
            .order_by("-completed_at", "-created_at")
            .first()
        )
        if latest_job:
            story.append(Spacer(1, 10))
            story.append(Paragraph("Cross-System Reconciliation Summary", h2))
            story.append(
                _styled_table(
                    [
                        ["Metric", "Count"],
                        [
                            f"Sources ({latest_job.source_a.name} vs {latest_job.source_b.name})",
                            "2",
                        ],
                        ["Employees Compared", str(latest_job.total_compared)],
                        ["Matched Employees", str(latest_job.matched_count)],
                        ["Mismatched Employees", str(latest_job.mismatch_count)],
                        ["Missing in Source A", str(latest_job.missing_in_a_count)],
                        ["Missing in Source B", str(latest_job.missing_in_b_count)],
                        ["Potential Duplicates", str(latest_job.duplicate_count)],
                    ],
                    col_widths=[280, 220],
                )
            )
            cat_rows = [["Discrepancy Category", "Open Findings"]]
            for row in (
                ReconciliationResult.objects.filter(
                    job=latest_job, resolution_status=ReconciliationResult.ResolutionStatus.OPEN
                )
                .values("mismatch_type")
                .annotate(count=Count("id"))
                .order_by("-count")
            ):
                cat_rows.append([row["mismatch_type"], str(row["count"])])
            if len(cat_rows) > 1:
                story.append(Spacer(1, 8))
                story.append(_styled_table(cat_rows, col_widths=[280, 220]))

        investigations = list(
            AIInvestigation.objects.filter(organization=organization).order_by("-created_at")[:5]
        )
        if investigations:
            story.append(Spacer(1, 10))
            story.append(Paragraph("Recent AI Investigations", h2))
            inv_rows = [["Title", "Target", "Severity", "Mode", "Status"]]
            for inv in investigations:
                mode_label = (
                    "Deterministic Fallback"
                    if (
                        inv.model_used == "deterministic-evidence-analyzer"
                        or inv.status == "FALLBACK_COMPLETED"
                    )
                    else inv.model_used
                )
                inv_rows.append(
                    [
                        inv.title[:38],
                        inv.target_id or inv.target_type,
                        inv.severity,
                        mode_label[:22],
                        inv.status,
                    ]
                )
            story.append(_styled_table(inv_rows, col_widths=[165, 85, 65, 110, 75]))

        story.append(Spacer(1, 10))
        if getattr(organization, "industry", "") in (
            "SYNTHETIC_ENTERPRISE_DEMO",
            "SYNTHETIC_LOAD_TEST",
        ):
            story.append(
                Paragraph(
                    "<b>Synthetic Data Disclaimer:</b> This report was generated from the synthetic "
                    "Northstar Global Enterprises demonstration dataset (ORACLE_HCM_ALLOW_LIVE=false).",
                    body,
                )
            )
            story.append(Spacer(1, 4))
        story.append(
            Paragraph(
                "<b>Recommendation:</b> Prioritize CRITICAL and HIGH validation failures before payroll or downstream HRIS sync.",
                body,
            )
        )

    elif report_type == "reconciliation":
        jobs = list(ReconciliationJob.objects.filter(organization=organization)[:5])
        story.append(Paragraph("Reconciliation Jobs Summary", h2))
        job_rows = [["Job Name", "Compared", "Matched", "Mismatched", "Missing A/B"]]
        for j in jobs:
            job_rows.append(
                [
                    j.name[:35],
                    str(j.total_compared),
                    str(j.matched_count),
                    str(j.mismatch_count),
                    f"{j.missing_in_a_count}/{j.missing_in_b_count}",
                ]
            )
        story.append(_styled_table(job_rows, col_widths=[190, 70, 70, 80, 90]))
        story.append(Spacer(1, 12))
        story.append(Paragraph("Detailed Reconciliation Mismatches (Top 25)", h2))
        res_rows = [["Employee", "Mismatch Type", "Field", "Source A", "Source B", "Severity"]]
        for r in ReconciliationResult.objects.filter(organization=organization)[:25]:
            res_rows.append(
                [
                    r.employee_identifier,
                    r.mismatch_type,
                    r.field_name,
                    (r.source_a_value or "-")[:22],
                    (r.source_b_value or "-")[:22],
                    r.severity,
                ]
            )
        story.append(_styled_table(res_rows, col_widths=[75, 115, 75, 85, 85, 65]))

    elif report_type == "validation":
        story.append(Paragraph("Validation Audit Findings (Top 30)", h2))
        rows = [["Employee", "Rule", "Severity", "Source", "Status", "Description"]]
        for v in ValidationResult.objects.filter(organization=organization).select_related(
            "rule", "data_source"
        )[:30]:
            rows.append(
                [
                    v.employee_identifier,
                    v.rule.rule_code,
                    v.severity,
                    v.data_source.name[:18],
                    v.status,
                    v.error_description[:55],
                ]
            )
        story.append(_styled_table(rows, col_widths=[70, 55, 60, 85, 60, 170]))

    elif report_type == "integration-health":
        story.append(Paragraph("Integration Execution History (Top 25)", h2))
        rows = [["Data Source", "Status", "Extracted", "Created/Upd", "Failed", "Duration (ms)"]]
        for ex in IntegrationExecution.objects.filter(organization=organization).select_related(
            "data_source"
        )[:25]:
            rows.append(
                [
                    ex.data_source.name[:24],
                    ex.status,
                    str(ex.records_extracted),
                    f"{ex.records_created}/{ex.records_updated}",
                    str(ex.records_failed),
                    str(ex.duration_ms),
                ]
            )
        story.append(_styled_table(rows, col_widths=[140, 70, 65, 80, 55, 90]))

    elif report_type == "ai-investigation":
        story.append(Paragraph("AI Root-Cause Investigations (Latest 15)", h2))
        rows = [["Title", "Issue Type", "Severity", "Confidence", "Status"]]
        for inv in AIInvestigation.objects.filter(organization=organization)[:15]:
            rows.append(
                [
                    inv.title[:40],
                    inv.issue_type,
                    inv.severity,
                    inv.confidence,
                    inv.status,
                ]
            )
        story.append(_styled_table(rows, col_widths=[180, 115, 65, 70, 70]))

    doc.build(story)
    return buf.getvalue()
