"""
Configurable Data Validation Engine (Module 2 — Refactored Day 13.2).

Evaluates active ValidationRule definitions against Employee and Assignment
records within an organization using an extensible rule-handler registry,
and persists ValidationResult records.
"""

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable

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


def _median(sorted_vals: list[float]) -> float:
    n = len(sorted_vals)
    mid = n // 2
    if n % 2 == 1:
        return sorted_vals[mid]
    return (sorted_vals[mid - 1] + sorted_vals[mid]) / 2.0


def _compute_median_mad(values: list[float]) -> tuple[float, float, int]:
    """Compute robust (median, MAD, count) for skewed compensation distributions."""
    n = len(values)
    if n == 0:
        return (0.0, 0.0, 0)
    sorted_vals = sorted(values)
    med = _median(sorted_vals)
    if n < 2:
        return (med, 0.0, n)
    abs_devs = sorted(abs(v - med) for v in sorted_vals)
    mad = _median(abs_devs)
    return (med, mad, n)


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


RuleHandler = Callable[[ValidationContext, ValidationRule, Employee], None]
RULE_REGISTRY: dict[str, RuleHandler] = {}


def register_rule(code: str):
    """Decorator to register a validation rule handler by canonical rule code."""

    def _decorator(fn: RuleHandler) -> RuleHandler:
        RULE_REGISTRY[code.upper()] = fn
        return fn

    return _decorator


# ---------------------------------------------------------------------------
# Core Rules (VAL-001 through VAL-010) — Preserved Behavior
# ---------------------------------------------------------------------------


@register_rule("VAL-001")
def _val_001_employee_number(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    if _is_missing(emp.employee_number):
        ctx.add_result(emp, rule, "Primary employee_number is blank.", rule.target_field, "")


@register_rule("VAL-002")
def _val_002_duplicate_emp_num(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    emp_num = (emp.employee_number or "").strip().lower()
    if emp_num and ctx.dup_counts[(emp.data_source_id, emp_num)] > 1:
        ctx.add_result(
            emp,
            rule,
            f"Duplicate employee_number '{emp.employee_number}' detected within {emp.data_source.name}.",
            rule.target_field,
            emp.employee_number,
        )


@register_rule("VAL-003")
def _val_003_full_name(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    if _is_missing(emp.full_name):
        ctx.add_result(emp, rule, "Employee full_name is empty.", rule.target_field, "")


@register_rule("VAL-004")
def _val_004_email(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    if _is_missing(emp.email) or not EMAIL_REGEX.match(emp.email.strip()):
        ctx.add_result(
            emp,
            rule,
            f"Email address '{emp.email}' is missing or invalid.",
            rule.target_field,
            emp.email or "",
        )


@register_rule("VAL-005")
def _val_005_employment_status(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    cfg = rule.rule_config_json or {}
    allowed = {s.upper() for s in cfg.get("allowed_values", DEFAULT_EMPLOYMENT_STATUSES)}
    val = (emp.employment_status or "").strip().upper()
    if not val or val not in allowed:
        ctx.add_result(
            emp,
            rule,
            f"Employment status '{emp.employment_status}' is not in allowed values {sorted(allowed)}.",
            rule.target_field,
            emp.employment_status or "",
        )


@register_rule("VAL-006")
def _val_006_hire_date(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    if emp.hire_date is None:
        ctx.add_result(emp, rule, "Hire date is missing.", rule.target_field, "NULL")


@register_rule("VAL-007")
def _val_007_effective_date(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    if emp.effective_date is None:
        ctx.add_result(emp, rule, "Effective date is missing.", rule.target_field, "NULL")
    elif emp.hire_date and emp.effective_date < emp.hire_date:
        ctx.add_result(
            emp,
            rule,
            f"Effective date ({emp.effective_date}) precedes hire date ({emp.hire_date}).",
            rule.target_field,
            str(emp.effective_date),
        )


@register_rule("VAL-008")
def _val_008_salary_required(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    if emp.salary_amount is None:
        ctx.add_result(emp, rule, "Salary amount is missing.", rule.target_field, "NULL")


@register_rule("VAL-009")
def _val_009_non_negative_salary(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    if emp.salary_amount is not None and emp.salary_amount < Decimal("0"):
        ctx.add_result(
            emp,
            rule,
            f"Salary amount ({emp.salary_amount}) cannot be negative.",
            rule.target_field,
            str(emp.salary_amount),
        )


@register_rule("VAL-010")
def _val_010_assignment_status(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
    cfg = rule.rule_config_json or {}
    allowed_asg = {s.upper() for s in cfg.get("allowed_values", DEFAULT_ASSIGNMENT_STATUSES)}
    for asg in ctx.assignments_by_emp.get(emp.id, []):
        st = (asg.assignment_status or "").strip().upper()
        if not st or st not in allowed_asg:
            ctx.add_result(
                emp,
                rule,
                f"Assignment '{asg.assignment_number}' has invalid status '{asg.assignment_status}'.",
                "assignment_status",
                asg.assignment_status or "",
            )


# ---------------------------------------------------------------------------
# Enterprise Lifecycle, Assignment & Compensation Rules (VAL-011 .. VAL-018)
# ---------------------------------------------------------------------------


@register_rule("VAL-011")
def _val_011_missing_primary_assignment(
    ctx: ValidationContext, rule: ValidationRule, emp: Employee
) -> None:
    if (emp.employment_status or "").strip().upper() != "ACTIVE":
        return
    asgs = ctx.assignments_by_emp.get(emp.id, [])
    active_primary = [
        a
        for a in asgs
        if a.is_primary
        and (a.assignment_status or "").strip().upper() == "ACTIVE"
        and _is_assignment_effective_on(a, ctx.as_of_date)
    ]
    if not active_primary:
        ctx.add_result(
            emp,
            rule,
            (
                f"ACTIVE employee '{emp.employee_number or emp.external_record_id}' has no "
                f"effective ACTIVE primary assignment as of {ctx.as_of_date} "
                f"(total assignments evaluated: {len(asgs)})."
            ),
            "is_primary",
            f"active_primary=0,total={len(asgs)}",
        )


@register_rule("VAL-012")
def _val_012_overlapping_primary_assignments(
    ctx: ValidationContext, rule: ValidationRule, emp: Employee
) -> None:
    cfg = rule.rule_config_json or {}
    allow_same_day = bool(cfg.get("allow_same_day_transition", False))
    active_primaries = [
        a
        for a in ctx.assignments_by_emp.get(emp.id, [])
        if a.is_primary
        and (a.assignment_status or "").strip().upper() == "ACTIVE"
        and not (
            a.effective_start_date
            and a.effective_end_date
            and a.effective_end_date < a.effective_start_date
        )
    ]
    if len(active_primaries) < 2:
        return

    overlapping_pairs: list[str] = []
    for i in range(len(active_primaries)):
        a = active_primaries[i]
        for j in range(i + 1, len(active_primaries)):
            b = active_primaries[j]
            if _ranges_overlap(
                a.effective_start_date,
                a.effective_end_date,
                b.effective_start_date,
                b.effective_end_date,
                allow_same_day_transition=allow_same_day,
            ):
                overlapping_pairs.append(
                    f"{a.assignment_number or a.external_assignment_id} vs "
                    f"{b.assignment_number or b.external_assignment_id}"
                )

    if overlapping_pairs:
        ctx.add_result(
            emp,
            rule,
            (
                f"Multiple overlapping ACTIVE primary assignments detected: "
                f"{', '.join(overlapping_pairs[:3])}."
            ),
            "is_primary",
            "; ".join(overlapping_pairs[:3]),
        )


@register_rule("VAL-013")
def _val_013_terminated_with_active_assignment(
    ctx: ValidationContext, rule: ValidationRule, emp: Employee
) -> None:
    if (emp.employment_status or "").strip().upper() != "TERMINATED":
        return
    for asg in ctx.assignments_by_emp.get(emp.id, []):
        if (asg.assignment_status or "").strip().upper() == "ACTIVE" and _is_assignment_effective_on(
            asg, ctx.as_of_date
        ):
            ctx.add_result(
                emp,
                rule,
                (
                    f"TERMINATED employee still holds effective ACTIVE assignment "
                    f"'{asg.assignment_number or asg.external_assignment_id}' "
                    f"(as of {ctx.as_of_date})."
                ),
                "assignment_status",
                asg.assignment_number or asg.external_assignment_id,
            )


@register_rule("VAL-014")
def _val_014_invalid_assignment_dates(
    ctx: ValidationContext, rule: ValidationRule, emp: Employee
) -> None:
    for asg in ctx.assignments_by_emp.get(emp.id, []):
        asg_id = asg.assignment_number or asg.external_assignment_id
        if (
            asg.effective_start_date
            and asg.effective_end_date
            and asg.effective_end_date < asg.effective_start_date
        ):
            ctx.add_result(
                emp,
                rule,
                (
                    f"Assignment '{asg_id}' effective_end_date ({asg.effective_end_date}) "
                    f"precedes effective_start_date ({asg.effective_start_date})."
                ),
                "effective_end_date",
                f"{asg.effective_start_date}..{asg.effective_end_date}",
            )
        if emp.hire_date and asg.effective_start_date and asg.effective_start_date < emp.hire_date:
            ctx.add_result(
                emp,
                rule,
                (
                    f"Assignment '{asg_id}' effective_start_date ({asg.effective_start_date}) "
                    f"precedes employee hire_date ({emp.hire_date})."
                ),
                "effective_start_date",
                str(asg.effective_start_date),
            )


@register_rule("VAL-015")
def _val_015_manager_hierarchy(
    ctx: ValidationContext, rule: ValidationRule, emp: Employee
) -> None:
    emp_num = (emp.employee_number or "").strip().lower()
    for asg in ctx.assignments_by_emp.get(emp.id, []):
        if not _is_assignment_effective_on(asg, ctx.as_of_date):
            continue
        if (asg.assignment_status or "").strip().upper() != "ACTIVE":
            continue
        mgr_raw = (asg.manager_employee_number or "").strip()
        if not mgr_raw:
            continue
        mgr_key = mgr_raw.lower()
        asg_id = asg.assignment_number or asg.external_assignment_id

        if emp_num and mgr_key == emp_num:
            ctx.add_result(
                emp,
                rule,
                f"Assignment '{asg_id}' has self-referential manager_employee_number '{mgr_raw}'.",
                "manager_employee_number",
                mgr_raw,
            )
            continue

        # Organization-wide lookup avoids flagging legitimate cross-source manager references
        mgr_records = ctx.org_employees_by_number.get(mgr_key, [])
        if not mgr_records:
            ctx.add_result(
                emp,
                rule,
                (
                    f"Assignment '{asg_id}' references manager '{mgr_raw}' which does not exist "
                    f"in any source for this organization."
                ),
                "manager_employee_number",
                mgr_raw,
            )
        elif all((m.employment_status or "").strip().upper() == "TERMINATED" for m in mgr_records):
            ctx.add_result(
                emp,
                rule,
                (
                    f"Assignment '{asg_id}' references manager '{mgr_raw}' whose organization "
                    f"records are all TERMINATED."
                ),
                "manager_employee_number",
                mgr_raw,
            )


@register_rule("VAL-016")
def _val_016_zero_salary_or_missing_currency(
    ctx: ValidationContext, rule: ValidationRule, emp: Employee
) -> None:
    if (emp.employment_status or "").strip().upper() != "ACTIVE":
        return
    if emp.salary_amount is not None and emp.salary_amount == Decimal("0"):
        ctx.add_result(
            emp,
            rule,
            "ACTIVE employee has a zero (0.00) salary_amount.",
            "salary_amount",
            str(emp.salary_amount),
        )
    elif emp.salary_amount is not None and _is_missing(emp.salary_currency):
        ctx.add_result(
            emp,
            rule,
            "ACTIVE employee has salary_amount populated but salary_currency is missing.",
            "salary_currency",
            "",
        )


@register_rule("VAL-017")
def _val_017_currency_inconsistency(
    ctx: ValidationContext, rule: ValidationRule, emp: Employee
) -> None:
    if emp.salary_amount is None or _is_missing(emp.salary_currency):
        return
    cfg = rule.rule_config_json or {}
    curr = emp.salary_currency.strip().upper()
    expected = (cfg.get("expected_currency") or "").strip().upper()
    if expected:
        if curr != expected:
            ctx.add_result(
                emp,
                rule,
                f"Salary currency '{curr}' differs from configured expected_currency '{expected}'.",
                "salary_currency",
                curr,
            )
        return

    if not bool(cfg.get("allow_dominant_fallback", False)):
        return

    dept_key = (emp.department or "").strip().lower()
    dominant = ctx.dept_dominant_currency.get(dept_key) or ctx.org_dominant_currency
    if dominant and curr != dominant:
        scope = f"department '{emp.department}'" if dept_key in ctx.dept_dominant_currency else "organization"
        ctx.add_result(
            emp,
            rule,
            (
                f"Non-authoritative currency variance (review only): salary currency '{curr}' "
                f"differs from majority {scope} currency '{dominant}'."
            ),
            "salary_currency",
            curr,
        )


@register_rule("VAL-018")
def _val_018_compensation_outlier(
    ctx: ValidationContext, rule: ValidationRule, emp: Employee
) -> None:
    if emp.salary_amount is None or emp.salary_amount <= Decimal("0") or _is_missing(emp.salary_currency):
        return
    cfg = rule.rule_config_json or {}
    min_sample = int(cfg.get("min_sample_size", 5))
    z_threshold = float(cfg.get("z_threshold", 3.5))

    curr = emp.salary_currency.strip().upper()
    dept_key = (emp.department or "").strip().lower()
    dept_stats = ctx.dept_currency_salary_stats.get((dept_key, curr))
    org_stats = ctx.org_currency_salary_stats.get(curr)

    if dept_stats and dept_stats[2] >= min_sample:
        med, mad, count = dept_stats
        scope = f"department '{emp.department}' ({curr})"
    elif org_stats and org_stats[2] >= min_sample:
        med, mad, count = org_stats
        scope = f"organization ({curr})"
    else:
        return

    if mad <= 0.0:
        return

    salary_val = float(emp.salary_amount)
    modified_z = 0.6745 * abs(salary_val - med) / mad
    if modified_z >= z_threshold:
        ctx.add_result(
            emp,
            rule,
            (
                f"Statistical compensation anomaly (review recommended, not a confirmed error): "
                f"salary {emp.salary_amount} {curr} has modified z-score {modified_z:.2f} vs "
                f"{scope} median {med:,.2f} (n={count}, MAD={mad:,.2f})."
            ),
            "salary_amount",
            f"{emp.salary_amount} {curr}",
        )


def _resolve_handler(rule: ValidationRule) -> RuleHandler | None:
    code = rule.rule_code.upper()
    if code in RULE_REGISTRY:
        return RULE_REGISTRY[code]

    cfg = rule.rule_config_json or {}
    rule_type = cfg.get("rule_type", "").lower()
    field_name = rule.target_field

    if rule_type == "required" and field_name == "employee_number":
        return RULE_REGISTRY["VAL-001"]
    if rule_type == "duplicate":
        return RULE_REGISTRY["VAL-002"]
    if rule_type == "required" and field_name == "full_name":
        return RULE_REGISTRY["VAL-003"]
    if rule_type == "email" or field_name == "email":
        return RULE_REGISTRY["VAL-004"]
    if rule_type == "enum" and field_name == "employment_status":
        return RULE_REGISTRY["VAL-005"]
    if rule_type == "required" and field_name == "hire_date":
        return RULE_REGISTRY["VAL-006"]
    if rule_type == "effective_date" or field_name == "effective_date":
        return RULE_REGISTRY["VAL-007"]
    if rule_type == "required" and field_name == "salary_amount":
        return RULE_REGISTRY["VAL-008"]
    if rule_type == "non_negative_salary":
        return RULE_REGISTRY["VAL-009"]
    if field_name == "assignment_status":
        return RULE_REGISTRY["VAL-010"]
    if rule_type == "required":
        def _generic_required(ctx: ValidationContext, r: ValidationRule, emp: Employee) -> None:
            val = getattr(emp, r.target_field, None)
            if _is_missing(val):
                ctx.add_result(
                    emp,
                    r,
                    f"Required field '{r.target_field}' is missing.",
                    r.target_field,
                    "",
                )

        return _generic_required
    return None


def _dominant_currency_from_counts(counter: Counter[str]) -> str:
    if not counter or sum(counter.values()) < 2:
        return ""
    most_common = counter.most_common(2)
    if len(most_common) == 2 and most_common[0][1] == most_common[1][1]:
        return ""
    return most_common[0][0]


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

    # Organization-wide employee lookup for cross-source manager & statistical baselines
    org_employees = list(
        Employee.objects.filter(organization=organization).only(
            "id", "employee_number", "employment_status", "department", "salary_amount", "salary_currency"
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
        k: dom for k, cnt in dept_currency_counts.items() if (dom := _dominant_currency_from_counts(cnt))
    }
    org_dominant_currency = _dominant_currency_from_counts(org_currency_counts)
    dept_currency_salary_stats = {
        k: _compute_median_mad(vals) for k, vals in dept_currency_salaries.items()
    }
    org_currency_salary_stats = {
        k: _compute_median_mad(vals) for k, vals in org_currency_salaries.items()
    }

    # Preload assignments per employee
    assignments_by_emp: dict[Any, list[Assignment]] = defaultdict(list)
    asg_qs = Assignment.objects.filter(organization=organization)
    if data_source:
        asg_qs = asg_qs.filter(data_source=data_source)
    for asg in asg_qs:
        assignments_by_emp[asg.employee_id].append(asg)

    now = timezone.now()
    ctx = ValidationContext(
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
        now=now,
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
