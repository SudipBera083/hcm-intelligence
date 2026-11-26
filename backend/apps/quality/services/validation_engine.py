"""
Configurable Data Validation Engine (Module 2).

Evaluates active ValidationRule definitions against Employee and Assignment
records within an organization and persists ValidationResult records.
"""

import re
from collections import defaultdict
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.employees.models import Assignment, Employee
from apps.integrations.models import AuditLog, DataSource
from apps.quality.models import ValidationResult, ValidationRule

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
DEFAULT_EMPLOYMENT_STATUSES = {"ACTIVE", "ON_LEAVE", "TERMINATED", "INACTIVE"}
DEFAULT_ASSIGNMENT_STATUSES = {"ACTIVE", "ON_LEAVE", "TERMINATED", "INACTIVE", "SUSPENDED"}


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


@transaction.atomic
def run_validation_scan(
    organization,
    data_source: DataSource | None = None,
    actor=None,
) -> dict[str, Any]:
    """
    Execute all active ValidationRule definitions for the organization.
    Refreshes OPEN validation results for the scanned scope.
    """
    rules = list(
        ValidationRule.objects.filter(organization=organization, is_active=True)
    )
    emp_qs = Employee.objects.filter(organization=organization).select_related("data_source")
    if data_source:
        emp_qs = emp_qs.filter(data_source=data_source)
    employees = list(emp_qs)

    # Clear existing OPEN results for the scanned scope before re-evaluating
    clear_qs = ValidationResult.objects.filter(
        organization=organization, status=ValidationResult.Status.OPEN
    )
    if data_source:
        clear_qs = clear_qs.filter(data_source=data_source)
    clear_qs.delete()

    # Precompute intra-source duplicates by (data_source_id, normalized employee_number)
    dup_counts: dict[tuple, int] = defaultdict(int)
    for emp in employees:
        emp_num = (emp.employee_number or "").strip().lower()
        if emp_num:
            dup_counts[(emp.data_source_id, emp_num)] += 1

    # Preload assignments per employee
    assignments_by_emp: dict[Any, list[Assignment]] = defaultdict(list)
    asg_qs = Assignment.objects.filter(organization=organization)
    if data_source:
        asg_qs = asg_qs.filter(data_source=data_source)
    for asg in asg_qs:
        assignments_by_emp[asg.employee_id].append(asg)

    results_to_create: list[ValidationResult] = []
    now = timezone.now()

    for rule in rules:
        code = rule.rule_code.upper()
        cfg = rule.rule_config_json or {}
        rule_type = cfg.get("rule_type", "").lower()

        for emp in employees:
            ident = emp.employee_number or emp.external_record_id
            violation_desc = None
            actual_val = ""
            field_name = rule.target_field

            if code == "VAL-001" or (rule_type == "required" and field_name == "employee_number"):
                if _is_missing(emp.employee_number):
                    violation_desc = "Primary employee_number is blank."
                    actual_val = ""
            elif code == "VAL-002" or rule_type == "duplicate":
                emp_num = (emp.employee_number or "").strip().lower()
                if emp_num and dup_counts[(emp.data_source_id, emp_num)] > 1:
                    violation_desc = (
                        f"Duplicate employee_number '{emp.employee_number}' detected within {emp.data_source.name}."
                    )
                    actual_val = emp.employee_number
            elif code == "VAL-003" or (rule_type == "required" and field_name == "full_name"):
                if _is_missing(emp.full_name):
                    violation_desc = "Employee full_name is empty."
                    actual_val = ""
            elif code == "VAL-004" or rule_type == "email" or field_name == "email":
                if _is_missing(emp.email) or not EMAIL_REGEX.match(emp.email.strip()):
                    violation_desc = f"Email address '{emp.email}' is missing or invalid."
                    actual_val = emp.email or ""
            elif code == "VAL-005" or (rule_type == "enum" and field_name == "employment_status"):
                allowed = {s.upper() for s in cfg.get("allowed_values", DEFAULT_EMPLOYMENT_STATUSES)}
                val = (emp.employment_status or "").strip().upper()
                if not val or val not in allowed:
                    violation_desc = f"Employment status '{emp.employment_status}' is not in allowed values {sorted(allowed)}."
                    actual_val = emp.employment_status or ""
            elif code == "VAL-006" or (rule_type == "required" and field_name == "hire_date"):
                if emp.hire_date is None:
                    violation_desc = "Hire date is missing."
                    actual_val = "NULL"
            elif code == "VAL-007" or rule_type == "effective_date" or field_name == "effective_date":
                if emp.effective_date is None:
                    violation_desc = "Effective date is missing."
                    actual_val = "NULL"
                elif emp.hire_date and emp.effective_date < emp.hire_date:
                    violation_desc = (
                        f"Effective date ({emp.effective_date}) precedes hire date ({emp.hire_date})."
                    )
                    actual_val = str(emp.effective_date)
            elif code == "VAL-008" or (rule_type == "required" and field_name == "salary_amount"):
                if emp.salary_amount is None:
                    violation_desc = "Salary amount is missing."
                    actual_val = "NULL"
            elif code == "VAL-009" or rule_type == "non_negative_salary":
                if emp.salary_amount is not None and emp.salary_amount < Decimal("0"):
                    violation_desc = f"Salary amount ({emp.salary_amount}) cannot be negative."
                    actual_val = str(emp.salary_amount)
            elif code == "VAL-010" or field_name == "assignment_status":
                allowed_asg = {s.upper() for s in cfg.get("allowed_values", DEFAULT_ASSIGNMENT_STATUSES)}
                for asg in assignments_by_emp.get(emp.id, []):
                    st = (asg.assignment_status or "").strip().upper()
                    if not st or st not in allowed_asg:
                        results_to_create.append(
                            ValidationResult(
                                organization=organization,
                                data_source=emp.data_source,
                                employee=emp,
                                rule=rule,
                                employee_identifier=ident,
                                severity=rule.severity,
                                error_description=(
                                    f"Assignment '{asg.assignment_number}' has invalid status '{asg.assignment_status}'."
                                ),
                                field_name="assignment_status",
                                actual_value=asg.assignment_status or "",
                                status=ValidationResult.Status.OPEN,
                                detected_at=now,
                            )
                        )
                continue
            elif rule_type == "required":
                val = getattr(emp, field_name, None)
                if _is_missing(val):
                    violation_desc = f"Required field '{field_name}' is missing."
                    actual_val = ""

            if violation_desc:
                results_to_create.append(
                    ValidationResult(
                        organization=organization,
                        data_source=emp.data_source,
                        employee=emp,
                        rule=rule,
                        employee_identifier=ident,
                        severity=rule.severity,
                        error_description=violation_desc,
                        field_name=field_name,
                        actual_value=str(actual_val)[:255],
                        status=ValidationResult.Status.OPEN,
                        detected_at=now,
                    )
                )

    ValidationResult.objects.bulk_create(results_to_create, batch_size=1000)

    by_severity = defaultdict(int)
    for r in results_to_create:
        by_severity[r.severity] += 1

    AuditLog.objects.create(
        organization=organization,
        actor=actor,
        action="VALIDATION_SCAN_COMPLETED",
        resource_type="DataSource" if data_source else "Organization",
        resource_id=str(data_source.id if data_source else organization.id),
        details_json={
            "records_scanned": len(employees),
            "failures_found": len(results_to_create),
        },
    )

    return {
        "records_scanned": len(employees),
        "rules_evaluated": len(rules),
        "failures_found": len(results_to_create),
        "by_severity": dict(by_severity),
    }
