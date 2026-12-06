"""Validation context construction and date/field predicate helpers."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from django.utils import timezone

from apps.employees.models import Assignment, Employee
from apps.integrations.models import DataSource
from apps.quality.models import ValidationResult, ValidationRule

from .validation_statistics import _compute_median_mad, _dominant_currency_from_counts

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
DEFAULT_EMPLOYMENT_STATUSES = {"ACTIVE", "ON_LEAVE", "TERMINATED", "INACTIVE"}
DEFAULT_ASSIGNMENT_STATUSES = {"ACTIVE", "ON_LEAVE", "TERMINATED", "INACTIVE", "SUSPENDED"}


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _is_assignment_effective_on(asg: Assignment, as_of: date) -> bool:
    if asg.effective_start_date and asg.effective_start_date > as_of:
        return False
    if asg.effective_end_date and asg.effective_end_date < as_of:
        return False
    return True


def _ranges_overlap(
    s1: date | None,
    e1: date | None,
    s2: date | None,
    e2: date | None,
    *,
    allow_same_day_transition: bool = False,
) -> bool:
    """
    Compare two effective-dated intervals under Oracle Fusion inclusive [start, end]
    semantics. When allow_same_day_transition=True, an exact end_1 == start_2 (or
    end_2 == start_1) handoff is treated as sequential rather than overlapping.
    """
    start_1 = s1 or date.min
    end_1 = e1 or date.max
    start_2 = s2 or date.min
    end_2 = e2 or date.max
    if allow_same_day_transition and (end_1 == start_2 or end_2 == start_1):
        return False
    return start_1 <= end_2 and start_2 <= end_1


@dataclass
class ValidationContext:
    """Preloaded organization-scoped datasets for deterministic rule evaluation."""

    organization: Any
    data_source: DataSource | None
    employees: list[Employee]
    assignments_by_emp: dict[Any, list[Assignment]]
    dup_counts: dict[tuple[Any, str], int]
    org_employees_by_number: dict[str, list[Employee]]
    dept_dominant_currency: dict[str, str]
    org_dominant_currency: str
    dept_currency_salary_stats: dict[tuple[str, str], tuple[float, float, int]]
    org_currency_salary_stats: dict[str, tuple[float, float, int]]
    as_of_date: date
    now: datetime
    results: list[ValidationResult] = field(default_factory=list)

    def add_result(
        self,
        emp: Employee,
        rule: ValidationRule,
        description: str,
        field_name: str,
        actual_value: Any = "",
    ) -> None:
        ident = emp.employee_number or emp.external_record_id
        self.results.append(
            ValidationResult(
                organization=self.organization,
                data_source=emp.data_source,
                employee=emp,
                rule=rule,
                employee_identifier=ident,
                severity=rule.severity,
                error_description=description,
                field_name=field_name,
                actual_value=str(actual_value)[:255],
                status=ValidationResult.Status.OPEN,
                detected_at=self.now,
            )
        )


def build_validation_context(
    organization: Any,
    employees: list[Employee],
    data_source: DataSource | None = None,
    as_of_date: date | None = None,
) -> ValidationContext:
    """Preload organization-scoped lookup maps, currency baselines, and assignments."""
    dup_counts: dict[tuple, int] = defaultdict(int)
    for emp in employees:
        emp_num = (emp.employee_number or "").strip().lower()
        if emp_num:
            dup_counts[(emp.data_source_id, emp_num)] += 1

    org_employees = list(
        Employee.objects.filter(organization=organization).only(
            "id",
            "employee_number",
            "employment_status",
            "department",
            "salary_amount",
            "salary_currency",
        )
    )
    org_employees_by_number: dict[str, list[Employee]] = defaultdict(list)
    dept_currency_counts: dict[str, Counter[str]] = defaultdict(Counter)
    org_currency_counts: Counter[str] = Counter()
    dept_currency_salaries: dict[tuple[str, str], list[float]] = defaultdict(list)
    org_currency_salaries: dict[str, list[float]] = defaultdict(list)

    for org_emp in org_employees:
        num_key = (org_emp.employee_number or "").strip().lower()
        if num_key:
            org_employees_by_number[num_key].append(org_emp)
        if org_emp.salary_amount is not None:
            curr = (org_emp.salary_currency or "").strip().upper()
            dept_key = (org_emp.department or "").strip().lower()
            if curr:
                org_currency_counts[curr] += 1
                if dept_key:
                    dept_currency_counts[dept_key][curr] += 1
                if org_emp.salary_amount > Decimal("0"):
                    sal_float = float(org_emp.salary_amount)
                    org_currency_salaries[curr].append(sal_float)
                    if dept_key:
                        dept_currency_salaries[(dept_key, curr)].append(sal_float)

    dept_dominant_currency = {
        k: dom
        for k, cnt in dept_currency_counts.items()
        if (dom := _dominant_currency_from_counts(cnt))
    }
    org_dominant_currency = _dominant_currency_from_counts(org_currency_counts)
    dept_currency_salary_stats = {
        k: _compute_median_mad(vals) for k, vals in dept_currency_salaries.items()
    }
    org_currency_salary_stats = {
        k: _compute_median_mad(vals) for k, vals in org_currency_salaries.items()
    }

    assignments_by_emp: dict[Any, list[Assignment]] = defaultdict(list)
    asg_qs = Assignment.objects.filter(organization=organization)
    if data_source:
        asg_qs = asg_qs.filter(data_source=data_source)
    for asg in asg_qs:
        assignments_by_emp[asg.employee_id].append(asg)

    return ValidationContext(
        organization=organization,
        data_source=data_source,
        employees=employees,
        assignments_by_emp=assignments_by_emp,
        dup_counts=dup_counts,
        org_employees_by_number=org_employees_by_number,
        dept_dominant_currency=dept_dominant_currency,
        org_dominant_currency=org_dominant_currency,
        dept_currency_salary_stats=dept_currency_salary_stats,
        org_currency_salary_stats=org_currency_salary_stats,
        as_of_date=as_of_date or timezone.localdate(),
        now=timezone.now(),
    )
