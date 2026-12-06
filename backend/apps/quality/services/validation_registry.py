"""Validation rule registry and dynamic rule-handler resolution."""

from collections.abc import Callable

from apps.employees.models import Employee
from apps.quality.models import ValidationRule

from .validation_context import ValidationContext, _is_missing

RuleHandler = Callable[[ValidationContext, ValidationRule, Employee], None]
RULE_REGISTRY: dict[str, RuleHandler] = {}


def register_rule(code: str):
    """Decorator to register a validation rule handler by canonical rule code."""

    def _decorator(fn: RuleHandler) -> RuleHandler:
        RULE_REGISTRY[code.upper()] = fn
        return fn

    return _decorator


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
