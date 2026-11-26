"""
Transparent Data Quality Scoring Engine (Module 4 + Day 7 SQL Aggregation).

Computes four distinct quality dimensions (0.0 - 100.0) and a weighted overall score
using database-level aggregation (O(1) memory) while preserving exact scoring logic:
1. Completeness (25%): Percentage of required core fields populated across employees.
2. Validity     (30%): Percentage of employees without open FORMAT/BUSINESS_RULE violations.
3. Uniqueness   (20%): Percentage of employees not flagged as intra-source duplicates.
4. Consistency  (25%): Percentage of compared records without open reconciliation mismatches.
"""

from typing import Any

from django.db.models import Count, Q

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
    emp_qs = Employee.objects.filter(organization=organization)
    agg = emp_qs.aggregate(
        total=Count("id"),
        has_emp_no=Count("id", filter=Q(employee_number__isnull=False) & ~Q(employee_number="")),
        has_full_name=Count("id", filter=Q(full_name__isnull=False) & ~Q(full_name="")),
        has_email=Count("id", filter=Q(email__isnull=False) & ~Q(email="")),
        has_hire_date=Count("id", filter=Q(hire_date__isnull=False)),
        has_salary=Count("id", filter=Q(salary_amount__isnull=False)),
        has_department=Count("id", filter=Q(department__isnull=False) & ~Q(department="")),
    )
    total_employees = agg["total"]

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

    # 1. Completeness (SQL-aggregated)
    total_cells = total_employees * len(CORE_REQUIRED_FIELDS)
    populated_cells = (
        agg["has_emp_no"]
        + agg["has_full_name"]
        + agg["has_email"]
        + agg["has_hire_date"]
        + agg["has_salary"]
        + agg["has_department"]
    )
    completeness = round((populated_cells / total_cells) * 100.0, 1)

    # 2. Validity & 3. Uniqueness (SQL distinct counts)
    open_val_base = ValidationResult.objects.filter(
        organization=organization,
        status=ValidationResult.Status.OPEN,
        employee__isnull=False,
    )
    invalid_emp_count = (
        open_val_base.filter(
            rule__category__in=[
                ValidationRule.Category.FORMAT,
                ValidationRule.Category.BUSINESS_RULE,
            ]
        )
        .values("employee_id")
        .distinct()
        .count()
    )
    duplicate_emp_count = (
        open_val_base.filter(
            Q(rule__rule_code="VAL-002")
            | Q(rule__category=ValidationRule.Category.CONSISTENCY)
        )
        .values("employee_id")
        .distinct()
        .count()
    )

    validity = round(((total_employees - invalid_emp_count) / total_employees) * 100.0, 1)
    uniqueness = round(((total_employees - duplicate_emp_count) / total_employees) * 100.0, 1)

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
