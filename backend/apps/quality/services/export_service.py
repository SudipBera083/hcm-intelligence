"""
CSV Export Service with Formula Injection Protection.

Neutralizes untrusted string cells that begin with formula-trigger characters
(=, +, -, @, tab, carriage return), including after leading whitespace or
control characters, while preserving legitimate numeric types (including
negative numbers) and all legitimate HR data.
"""

import csv
from decimal import Decimal
from typing import Any

from django.http import HttpResponse

from apps.employees.models import Employee
from apps.integrations.models import IntegrationExecution
from apps.quality.models import ReconciliationResult, ValidationResult

FORMULA_TRIGGER_CHARS = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> Any:
    """
    Sanitize a single CSV cell against spreadsheet formula injection.

    Numeric types (int, float, Decimal, excluding bool) are returned unchanged
    so legitimate negative numbers remain numeric. Untrusted string values
    starting with formula triggers (=, +, -, @, tab, CR) — either directly or
    after leading whitespace/control characters — are prefixed with `'`.
    """
    if value is None:
        return ""
    if not isinstance(value, bool) and isinstance(value, (int, float, Decimal)):
        return value

    text = str(value)
    if not text:
        return text

    if text[0] in FORMULA_TRIGGER_CHARS:
        return f"'{text}"

    # Strip leading whitespace and ASCII control characters (0x00-0x1F, 0x7F)
    idx = 0
    length = len(text)
    while idx < length and (text[idx].isspace() or ord(text[idx]) < 32 or ord(text[idx]) == 127):
        idx += 1

    if idx < length and text[idx] in ("=", "+", "-", "@"):
        return f"'{text}"

    return text


def _write_sanitized_row(writer: Any, row: list[Any]) -> None:
    writer.writerow([sanitize_csv_cell(cell) for cell in row])


def build_csv_export_response(organization: Any, report_type: str) -> HttpResponse:
    """Build a sanitized CSV HttpResponse for the requested report_type."""
    if report_type == "employees":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="employees_report.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "External ID",
                "Employee Number",
                "Full Name",
                "Email",
                "Department",
                "Employment Status",
                "Hire Date",
                "Effective Date",
                "Salary",
                "Currency",
                "Data Source",
            ]
        )
        for e in (
            Employee.objects.filter(organization=organization)
            .select_related("data_source")
            .iterator(chunk_size=1000)
        ):
            _write_sanitized_row(
                writer,
                [
                    e.external_record_id,
                    e.employee_number,
                    e.full_name,
                    e.email,
                    e.department,
                    e.employment_status,
                    e.hire_date or "",
                    e.effective_date or "",
                    e.salary_amount if e.salary_amount is not None else "",
                    e.salary_currency,
                    e.data_source.name,
                ],
            )
        return response

    if report_type == "validations":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="validations_report.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "Employee Identifier",
                "Rule Code",
                "Rule Name",
                "Severity",
                "Field",
                "Actual Value",
                "Description",
                "Source",
                "Status",
                "Detected At",
            ]
        )
        for v in (
            ValidationResult.objects.filter(organization=organization)
            .select_related("rule", "data_source")
            .iterator(chunk_size=1000)
        ):
            _write_sanitized_row(
                writer,
                [
                    v.employee_identifier,
                    v.rule.rule_code,
                    v.rule.name,
                    v.severity,
                    v.field_name,
                    v.actual_value,
                    v.error_description,
                    v.data_source.name,
                    v.status,
                    v.detected_at.isoformat(),
                ],
            )
        return response

    if report_type == "reconciliations":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="reconciliations_report.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "Job Name",
                "Employee Identifier",
                "Mismatch Type",
                "Field",
                "Source A Value",
                "Source B Value",
                "Severity",
                "Resolution Status",
                "Created At",
            ]
        )
        for r in (
            ReconciliationResult.objects.filter(organization=organization)
            .select_related("job")
            .iterator(chunk_size=1000)
        ):
            _write_sanitized_row(
                writer,
                [
                    r.job.name,
                    r.employee_identifier,
                    r.mismatch_type,
                    r.field_name,
                    r.source_a_value,
                    r.source_b_value,
                    r.severity,
                    r.resolution_status,
                    r.created_at.isoformat(),
                ],
            )
        return response

    if report_type == "executions":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="executions_report.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "Execution ID",
                "Data Source",
                "Status",
                "Started At",
                "Completed At",
                "Duration (ms)",
                "Records Processed",
                "Records Failed",
                "Retry Count",
                "Error Message",
            ]
        )
        for ex in (
            IntegrationExecution.objects.filter(organization=organization)
            .select_related("data_source")
            .iterator(chunk_size=1000)
        ):
            _write_sanitized_row(
                writer,
                [
                    str(ex.id),
                    ex.data_source.name,
                    ex.status,
                    ex.started_at.isoformat() if ex.started_at else "",
                    ex.completed_at.isoformat() if ex.completed_at else "",
                    ex.duration_ms,
                    ex.records_processed,
                    ex.records_failed,
                    ex.retry_count,
                    ex.error_message,
                ],
            )
        return response

    raise ValueError(f"Unsupported report_type '{report_type}'.")
