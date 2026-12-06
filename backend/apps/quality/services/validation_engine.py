"""
Configurable Data Validation Engine (Module 2).

Orchestrates active ValidationRule evaluation using cohesive context, statistics,
registry, and rule modules while preserving the public run_validation_scan API.
"""

from collections import defaultdict
from datetime import date
from typing import Any

from django.db import transaction

from apps.employees.models import Employee
from apps.integrations.models import AuditLog, DataSource
from apps.quality.models import ValidationResult, ValidationRule

from . import validation_rules  # noqa: F401 - registers VAL-001..VAL-018
from .validation_context import ValidationContext, build_validation_context
from .validation_registry import RULE_REGISTRY, _resolve_handler, register_rule

__all__ = [
    "RULE_REGISTRY",
    "ValidationContext",
    "register_rule",
    "_resolve_handler",
    "run_validation_scan",
]


@transaction.atomic
def run_validation_scan(
    organization,
    data_source: DataSource | None = None,
    actor=None,
    as_of_date: date | None = None,
) -> dict[str, Any]:
    """
    Execute all active ValidationRule definitions for the organization.
    Refreshes OPEN validation results for the scanned scope.
    """
    rules = list(ValidationRule.objects.filter(organization=organization, is_active=True))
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

    ctx = build_validation_context(
        organization=organization,
        employees=employees,
        data_source=data_source,
        as_of_date=as_of_date,
    )

    for rule in rules:
        handler = _resolve_handler(rule)
        if handler is None:
            continue
        for emp in employees:
            handler(ctx, rule, emp)

    ValidationResult.objects.bulk_create(ctx.results, batch_size=1000)

    by_severity = defaultdict(int)
    for r in ctx.results:
        by_severity[r.severity] += 1

    AuditLog.objects.create(
        organization=organization,
        actor=actor,
        action="VALIDATION_SCAN_COMPLETED",
        resource_type="DataSource" if data_source else "Organization",
        resource_id=str(data_source.id if data_source else organization.id),
        details_json={
            "records_scanned": len(employees),
            "failures_found": len(ctx.results),
        },
    )

    return {
        "records_scanned": len(employees),
        "rules_evaluated": len(rules),
        "failures_found": len(ctx.results),
        "by_severity": dict(by_severity),
    }
