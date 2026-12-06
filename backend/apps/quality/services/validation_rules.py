"""Registered validation rules VAL-001 through VAL-018."""

from decimal import Decimal

from apps.employees.models import Employee
from apps.quality.models import ValidationRule

from .validation_context import (
    DEFAULT_ASSIGNMENT_STATUSES,
    DEFAULT_EMPLOYMENT_STATUSES,
    EMAIL_REGEX,
    ValidationContext,
    _is_assignment_effective_on,
    _is_missing,
    _ranges_overlap,
)
from .validation_registry import register_rule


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
def _val_009_non_negative_salary(
    ctx: ValidationContext, rule: ValidationRule, emp: Employee
) -> None:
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
        if (
            asg.assignment_status or ""
        ).strip().upper() == "ACTIVE" and _is_assignment_effective_on(asg, ctx.as_of_date):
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
def _val_015_manager_hierarchy(ctx: ValidationContext, rule: ValidationRule, emp: Employee) -> None:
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
        scope = (
            f"department '{emp.department}'"
            if dept_key in ctx.dept_dominant_currency
            else "organization"
        )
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
    if (
        emp.salary_amount is None
        or emp.salary_amount <= Decimal("0")
        or _is_missing(emp.salary_currency)
    ):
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
