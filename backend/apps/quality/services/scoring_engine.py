"""
Transparent Data Quality Scoring Engine (Module 4).

Computes four distinct quality dimensions (0.0 - 100.0) and a weighted overall score:
1. Completeness (25%): Percentage of required core fields populated across employees.
2. Validity     (30%): Percentage of employees without open FORMAT/BUSINESS_RULE violations.
3. Uniqueness   (20%): Percentage of employees not flagged as intra-source duplicates.
4. Consistency  (25%): Percentage of compared records without open reconciliation mismatches.
"""

from typing import Any

from apps.employees.models import Employee
from apps.quality.models import (
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)

CORE_REQUIRED_FIELDS = (
    "employee_number",
    "full_name",
    "email",
    "hire_date",
    "salary_amount",
    "department",
)


def calculate_quality_scores(organization) -> dict[str, Any]:
    employees = list(Employee.objects.filter(organization=organization))
    total_employees = len(employees)

    if total_employees == 0:
        return {
            "overall_score": 100.0,
            "completeness": 100.0,
            "validity": 100.0,
            "uniqueness": 100.0,
            "consistency": 100.0,
            "methodology": (
                "Weighted average: Completeness (25%), Validity (30%), "
                "Uniqueness (20%), Consistency (25%)."
            ),
        }

    # 1. Completeness
    total_cells = total_employees * len(CORE_REQUIRED_FIELDS)
    populated_cells = 0
    for emp in employees:
        for field in CORE_REQUIRED_FIELDS:
            val = getattr(emp, field, None)
            if val is not None and (not isinstance(val, str) or val.strip() != ""):
                populated_cells += 1
    completeness = round((populated_cells / total_cells) * 100.0, 1)

    # 2. Validity (FORMAT & BUSINESS_RULE open violations)
    open_validations = ValidationResult.objects.filter(
        organization=organization,
        status=ValidationResult.Status.OPEN,
    ).select_related("rule")

    invalid_emp_ids = set()
    duplicate_emp_ids = set()
    for vr in open_validations:
        if vr.employee_id is None:
            continue
        if vr.rule.rule_code == "VAL-002" or vr.rule.category == ValidationRule.Category.CONSISTENCY:
            duplicate_emp_ids.add(vr.employee_id)
        if vr.rule.category in (
            ValidationRule.Category.FORMAT,
            ValidationRule.Category.BUSINESS_RULE,
        ):
            invalid_emp_ids.add(vr.employee_id)

    validity = round(((total_employees - len(invalid_emp_ids)) / total_employees) * 100.0, 1)

    # 3. Uniqueness
    uniqueness = round(((total_employees - len(duplicate_emp_ids)) / total_employees) * 100.0, 1)

    # 4. Consistency (based on latest reconciliation job & open mismatches)
    latest_job = (
        ReconciliationJob.objects.filter(
            organization=organization, status=ReconciliationJob.Status.COMPLETED
        )
        .order_by("-completed_at")
        .first()
    )
    if latest_job and latest_job.total_compared > 0:
        open_mismatch_idents = (
            ReconciliationResult.objects.filter(
                organization=organization,
                job=latest_job,
                resolution_status__in=[
                    ReconciliationResult.ResolutionStatus.OPEN,
                    ReconciliationResult.ResolutionStatus.INVESTIGATING,
                ],
            )
            .values("employee_identifier")
            .distinct()
            .count()
        )
        consistent_ratio = max(
            0.0, (latest_job.total_compared - open_mismatch_idents) / latest_job.total_compared
        )
        consistency = round(consistent_ratio * 100.0, 1)
    else:
        consistency = 100.0

    overall = round(
        completeness * 0.25 + validity * 0.30 + uniqueness * 0.20 + consistency * 0.25,
        1,
    )

    return {
        "overall_score": overall,
        "completeness": completeness,
        "validity": validity,
        "uniqueness": uniqueness,
        "consistency": consistency,
        "methodology": (
            "Weighted average: Completeness (25% core field population), "
            "Validity (30% format & business-rule compliance), "
            "Uniqueness (20% intra-source non-duplication), "
            "Consistency (25% cross-system reconciliation alignment)."
        ),
    }
