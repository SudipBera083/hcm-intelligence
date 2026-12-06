"""
Cross-System Reconciliation Engine (Module 3).

Compares employee records between two DataSources using Identity Resolution
and configurable field mapping, detecting missing records, duplicates, and
salary, department, status, effective-date, and general field mismatches.
"""

from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.integrations.models import AuditLog, DataSource
from apps.quality.models import (
    EmployeeMatch,
    ReconciliationJob,
    ReconciliationResult,
    ValidationRule,
)

from .analytics_engine import record_quality_snapshot, sync_drift_from_reconciliation
from .identity_resolution import resolve_identities

DEFAULT_COMPARISON_FIELDS = [
    (
        "salary_amount",
        ReconciliationResult.MismatchType.SALARY_MISMATCH,
        ValidationRule.Severity.HIGH,
    ),
    (
        "employment_status",
        ReconciliationResult.MismatchType.STATUS_MISMATCH,
        ValidationRule.Severity.CRITICAL,
    ),
    (
        "effective_date",
        ReconciliationResult.MismatchType.DATE_MISMATCH,
        ValidationRule.Severity.MEDIUM,
    ),
    ("department", ReconciliationResult.MismatchType.FIELD_MISMATCH, ValidationRule.Severity.LOW),
    ("email", ReconciliationResult.MismatchType.FIELD_MISMATCH, ValidationRule.Severity.MEDIUM),
    ("full_name", ReconciliationResult.MismatchType.FIELD_MISMATCH, ValidationRule.Severity.MEDIUM),
]


def _values_equal(field_name: str, val_a: Any, val_b: Any) -> bool:
    if val_a is None and val_b is None:
        return True
    if field_name == "salary_amount":
        if val_a is None or val_b is None:
            return val_a is None and val_b is None
        return Decimal(str(val_a)) == Decimal(str(val_b))
    return str(val_a or "").strip().lower() == str(val_b or "").strip().lower()


@transaction.atomic
def run_reconciliation(
    organization,
    source_a: DataSource,
    source_b: DataSource,
    actor=None,
    name: str = "",
    field_mapping: dict[str, str] | None = None,
) -> ReconciliationJob:
    """
    Execute a full reconciliation job between source_a and source_b.
    Stores ReconciliationJob and ReconciliationResult records.
    """
    started_at = timezone.now()
    job = ReconciliationJob.objects.create(
        organization=organization,
        name=name or f"{source_a.name} vs {source_b.name}",
        source_a=source_a,
        source_b=source_b,
        status=ReconciliationJob.Status.RUNNING,
        started_at=started_at,
        triggered_by=actor,
    )

    resolve_identities(organization, source_a, source_b, actor=actor)
    matches = list(
        EmployeeMatch.objects.filter(
            organization=organization, source_a=source_a, source_b=source_b
        ).select_related("employee_a", "employee_b")
    )

    results_to_create: list[ReconciliationResult] = []
    matched_clean = 0
    mismatch_count = 0
    missing_a = 0
    missing_b = 0
    dup_count = 0

    for m in matches:
        if m.match_type == EmployeeMatch.MatchType.POTENTIAL_DUPLICATE:
            dup_count += 1
            in_a = m.employee_a is not None
            results_to_create.append(
                ReconciliationResult(
                    organization=organization,
                    job=job,
                    employee_identifier=m.employee_identifier,
                    mismatch_type=ReconciliationResult.MismatchType.DUPLICATE_RECORD,
                    field_name="employee_number",
                    source_a_value="Duplicate in Source A" if in_a else "",
                    source_b_value="Duplicate in Source B" if not in_a else "",
                    severity=ValidationRule.Severity.CRITICAL,
                )
            )
            continue

        if m.match_type == EmployeeMatch.MatchType.MISSING_IN_A:
            missing_a += 1
            results_to_create.append(
                ReconciliationResult(
                    organization=organization,
                    job=job,
                    employee_identifier=m.employee_identifier,
                    mismatch_type=ReconciliationResult.MismatchType.MISSING_IN_SOURCE_A,
                    field_name="employee_number",
                    source_a_value="",
                    source_b_value=m.employee_identifier,
                    severity=ValidationRule.Severity.HIGH,
                )
            )
            continue

        if m.match_type == EmployeeMatch.MatchType.MISSING_IN_B:
            missing_b += 1
            results_to_create.append(
                ReconciliationResult(
                    organization=organization,
                    job=job,
                    employee_identifier=m.employee_identifier,
                    mismatch_type=ReconciliationResult.MismatchType.MISSING_IN_SOURCE_B,
                    field_name="employee_number",
                    source_a_value=m.employee_identifier,
                    source_b_value="",
                    severity=ValidationRule.Severity.HIGH,
                )
            )
            continue

        emp_a = m.employee_a
        emp_b = m.employee_b
        if not emp_a or not emp_b:
            continue

        record_has_mismatch = False
        for field_a, mismatch_type, severity in DEFAULT_COMPARISON_FIELDS:
            field_b = (field_mapping or {}).get(field_a, field_a)
            val_a = getattr(emp_a, field_a, None)
            val_b = getattr(emp_b, field_b, None)
            if not _values_equal(field_a, val_a, val_b):
                record_has_mismatch = True
                results_to_create.append(
                    ReconciliationResult(
                        organization=organization,
                        job=job,
                        employee_identifier=m.employee_identifier,
                        mismatch_type=mismatch_type,
                        field_name=field_a,
                        source_a_value=str(val_a or "")[:255],
                        source_b_value=str(val_b or "")[:255],
                        severity=severity,
                    )
                )

        if record_has_mismatch:
            mismatch_count += 1
        else:
            matched_clean += 1

    ReconciliationResult.objects.bulk_create(results_to_create, batch_size=1000)

    job.status = ReconciliationJob.Status.COMPLETED
    job.completed_at = timezone.now()
    job.total_compared = len(matches)
    job.matched_count = matched_clean
    job.mismatch_count = mismatch_count
    job.missing_in_a_count = missing_a
    job.missing_in_b_count = missing_b
    job.duplicate_count = dup_count
    job.save()

    sync_drift_from_reconciliation(job)
    record_quality_snapshot(organization)

    AuditLog.objects.create(
        organization=organization,
        actor=actor,
        action="RECONCILIATION_COMPLETED",
        resource_type="ReconciliationJob",
        resource_id=str(job.id),
        details_json={
            "name": job.name,
            "total_compared": job.total_compared,
            "mismatches": len(results_to_create),
        },
    )

    return job
