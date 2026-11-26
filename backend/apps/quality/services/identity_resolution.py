"""
Employee Identity Resolution Engine (Module 1).

Matches employee records across two HR data sources using:
- Exact source-specific employee_number matching (100% confidence)
- Configurable field matching (e.g., email, full_name)
- Intra-source duplicate detection (never classifies the same employee
  across different HR systems as a duplicate)
- Missing employee detection across sources
"""

from collections import defaultdict
from decimal import Decimal
from typing import Any

from django.db import transaction

from apps.employees.models import Employee
from apps.integrations.models import AuditLog, DataSource
from apps.quality.models import EmployeeMatch


def _normalize(val: Any) -> str:
    return str(val or "").strip().lower()


def find_intra_source_duplicates(employees: list[Employee]) -> dict[str, list[Employee]]:
    """
    Detect potential duplicates WITHIN the same DataSource by non-empty employee_number.
    Never treats records in different DataSources as duplicates.
    """
    by_emp_num: dict[str, list[Employee]] = defaultdict(list)
    for emp in employees:
        key = _normalize(emp.employee_number)
        if key:
            by_emp_num[key].append(emp)
    return {k: v for k, v in by_emp_num.items() if len(v) > 1}


@transaction.atomic
def resolve_identities(
    organization,
    source_a: DataSource,
    source_b: DataSource,
    match_fields: list[str] | None = None,
    actor=None,
) -> dict[str, Any]:
    """
    Resolve employee identities between source_a and source_b.
    Replaces prior EmployeeMatch records for the (organization, source_a, source_b) pair.
    """
    fields_to_match = match_fields or ["email", "full_name"]

    emps_a = list(
        Employee.objects.filter(organization=organization, data_source=source_a)
    )
    emps_b = list(
        Employee.objects.filter(organization=organization, data_source=source_b)
    )

    EmployeeMatch.objects.filter(
        organization=organization, source_a=source_a, source_b=source_b
    ).delete()

    created_matches: list[EmployeeMatch] = []

    # 1. Intra-source duplicate detection
    dups_a = find_intra_source_duplicates(emps_a)
    dups_b = find_intra_source_duplicates(emps_b)
    duplicate_emp_ids = set()

    for key, dup_list in dups_a.items():
        for emp in dup_list[1:]:
            duplicate_emp_ids.add(emp.id)
            created_matches.append(
                EmployeeMatch(
                    organization=organization,
                    source_a=source_a,
                    source_b=source_b,
                    employee_a=emp,
                    employee_identifier=emp.employee_number or emp.external_record_id,
                    match_type=EmployeeMatch.MatchType.POTENTIAL_DUPLICATE,
                    confidence_score=Decimal("95.00"),
                    matched_fields_json=["employee_number"],
                    review_status=EmployeeMatch.ReviewStatus.PENDING_REVIEW,
                )
            )

    for key, dup_list in dups_b.items():
        for emp in dup_list[1:]:
            duplicate_emp_ids.add(emp.id)
            created_matches.append(
                EmployeeMatch(
                    organization=organization,
                    source_a=source_a,
                    source_b=source_b,
                    employee_b=emp,
                    employee_identifier=emp.employee_number or emp.external_record_id,
                    match_type=EmployeeMatch.MatchType.POTENTIAL_DUPLICATE,
                    confidence_score=Decimal("95.00"),
                    matched_fields_json=["employee_number"],
                    review_status=EmployeeMatch.ReviewStatus.PENDING_REVIEW,
                )
            )

    # Index primary records by employee_number
    map_a_by_id: dict[str, Employee] = {}
    for emp in emps_a:
        k = _normalize(emp.employee_number)
        if k and k not in map_a_by_id:
            map_a_by_id[k] = emp

    map_b_by_id: dict[str, Employee] = {}
    for emp in emps_b:
        k = _normalize(emp.employee_number)
        if k and k not in map_b_by_id:
            map_b_by_id[k] = emp

    matched_a_ids = set()
    matched_b_ids = set()

    # 2. Exact employee_number matching across source_a and source_b
    for key, emp_a in map_a_by_id.items():
        if key in map_b_by_id:
            emp_b = map_b_by_id[key]
            matched_a_ids.add(emp_a.id)
            matched_b_ids.add(emp_b.id)
            created_matches.append(
                EmployeeMatch(
                    organization=organization,
                    source_a=source_a,
                    source_b=source_b,
                    employee_a=emp_a,
                    employee_b=emp_b,
                    employee_identifier=emp_a.employee_number,
                    match_type=EmployeeMatch.MatchType.EXACT_ID,
                    confidence_score=Decimal("100.00"),
                    matched_fields_json=["employee_number"],
                    review_status=EmployeeMatch.ReviewStatus.AUTO_MATCHED,
                )
            )

    # 3. Configurable field matching for remaining unmatched records (O(N) hash-indexed)
    unmatched_a = [e for e in emps_a if e.id not in matched_a_ids]
    unmatched_b = [e for e in emps_b if e.id not in matched_b_ids]

    b_field_index: dict[str, dict[str, list[Employee]]] = {
        f: defaultdict(list) for f in fields_to_match
    }
    for emp_b in unmatched_b:
        for f in fields_to_match:
            vb = _normalize(getattr(emp_b, f, ""))
            if vb:
                b_field_index[f][vb].append(emp_b)

    for emp_a in unmatched_a:
        candidate_fields: dict[Any, list[str]] = defaultdict(list)
        candidate_objs: dict[Any, Employee] = {}
        for f in fields_to_match:
            va = _normalize(getattr(emp_a, f, ""))
            if not va:
                continue
            for emp_b in b_field_index[f].get(va, ()):
                if emp_b.id not in matched_b_ids:
                    candidate_fields[emp_b.id].append(f)
                    candidate_objs[emp_b.id] = emp_b

        best_b = None
        best_fields: list[str] = []
        for b_id, matched_on in candidate_fields.items():
            if len(matched_on) > len(best_fields):
                best_fields = matched_on
                best_b = candidate_objs[b_id]

        if best_b and best_fields:
            matched_a_ids.add(emp_a.id)
            matched_b_ids.add(best_b.id)
            confidence = Decimal(min(95, 60 + 15 * len(best_fields)))
            created_matches.append(
                EmployeeMatch(
                    organization=organization,
                    source_a=source_a,
                    source_b=source_b,
                    employee_a=emp_a,
                    employee_b=best_b,
                    employee_identifier=(
                        emp_a.employee_number
                        or best_b.employee_number
                        or emp_a.external_record_id
                    ),
                    match_type=EmployeeMatch.MatchType.FIELD_MATCH,
                    confidence_score=confidence,
                    matched_fields_json=best_fields,
                    review_status=EmployeeMatch.ReviewStatus.PENDING_REVIEW,
                )
            )

    # 4. Missing records in Source B / Source A (skip secondary duplicate records)
    for emp_a in emps_a:
        if emp_a.id not in matched_a_ids and emp_a.id not in duplicate_emp_ids:
            created_matches.append(
                EmployeeMatch(
                    organization=organization,
                    source_a=source_a,
                    source_b=source_b,
                    employee_a=emp_a,
                    employee_identifier=emp_a.employee_number or emp_a.external_record_id,
                    match_type=EmployeeMatch.MatchType.MISSING_IN_B,
                    confidence_score=Decimal("0.00"),
                    matched_fields_json=[],
                    review_status=EmployeeMatch.ReviewStatus.PENDING_REVIEW,
                )
            )

    for emp_b in emps_b:
        if emp_b.id not in matched_b_ids and emp_b.id not in duplicate_emp_ids:
            created_matches.append(
                EmployeeMatch(
                    organization=organization,
                    source_a=source_a,
                    source_b=source_b,
                    employee_b=emp_b,
                    employee_identifier=emp_b.employee_number or emp_b.external_record_id,
                    match_type=EmployeeMatch.MatchType.MISSING_IN_A,
                    confidence_score=Decimal("0.00"),
                    matched_fields_json=[],
                    review_status=EmployeeMatch.ReviewStatus.PENDING_REVIEW,
                )
            )

    EmployeeMatch.objects.bulk_create(created_matches, batch_size=1000)

    AuditLog.objects.create(
        organization=organization,
        actor=actor,
        action="IDENTITY_RESOLUTION_COMPLETED",
        resource_type="EmployeeMatch",
        resource_id=f"{source_a.name} vs {source_b.name}",
        details_json={"total_matches": len(created_matches)},
    )

    return {
        "total_records": len(created_matches),
        "exact_matches": sum(
            1 for m in created_matches if m.match_type == EmployeeMatch.MatchType.EXACT_ID
        ),
        "field_matches": sum(
            1 for m in created_matches if m.match_type == EmployeeMatch.MatchType.FIELD_MATCH
        ),
        "potential_duplicates": sum(
            1
            for m in created_matches
            if m.match_type == EmployeeMatch.MatchType.POTENTIAL_DUPLICATE
        ),
        "missing_in_a": sum(
            1 for m in created_matches if m.match_type == EmployeeMatch.MatchType.MISSING_IN_A
        ),
        "missing_in_b": sum(
            1 for m in created_matches if m.match_type == EmployeeMatch.MatchType.MISSING_IN_B
        ),
    }
