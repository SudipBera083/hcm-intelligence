"""
Enterprise Synthetic HR Data & Demo Engine (Day 13.2.26).

Generates a deterministic, reproducible two-source enterprise HR dataset
(Oracle Fusion-style HRIS + Generic Mock HRIS), normalizes and ingests
records through the existing connector layer in bounded chunks, records
IntegrationExecution history, runs all 18 ValidationRules, executes
Identity Resolution & Reconciliation, and creates evidence-backed
AIInvestigations using deterministic fallback (GEMINI_API_KEY="").
"""

import os
import random
import secrets
import time
import tracemalloc
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.accounts.models import Organization, User
from apps.employees.models import Assignment, Employee
from apps.integrations.connectors import (
    ExtractionResult,
    MockHRISConnector,
    OracleFusionHCMConnector,
    SyncCounts,
)
from apps.integrations.models import AuditLog, DataSource, IntegrationExecution
from apps.quality.ai_service import GeminiInvestigationService, gather_investigation_evidence
from apps.quality.models import (
    AIInvestigation,
    EmployeeMatch,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)
from apps.quality.services.reconciliation_engine import run_reconciliation
from apps.quality.services.scoring_engine import calculate_quality_scores
from apps.quality.services.validation_engine import run_validation_scan

DEMO_ORG_INDUSTRY = "SYNTHETIC_ENTERPRISE_DEMO"
DEFAULT_ORG_NAME = "Northstar Global Enterprises"
SOURCE_A_NAME = "Northstar Oracle Fusion HCM (Synthetic)"
SOURCE_B_NAME = "Northstar Global HRIS (Synthetic)"

FIRST_NAMES = (
    "Aarav",
    "Maya",
    "Liam",
    "Priya",
    "Noah",
    "Sofia",
    "Ethan",
    "Chloe",
    "Marcus",
    "Hannah",
    "Lucas",
    "Zoe",
    "Elena",
    "Devon",
    "Owen",
    "Nadia",
    "Mateo",
    "Aria",
    "Julian",
    "Kira",
)
LAST_NAMES = (
    "Lin",
    "Patel",
    "OConnor",
    "Nair",
    "Gomez",
    "Brooks",
    "Kim",
    "Vance",
    "Alvarez",
    "Chen",
    "Bennett",
    "Rostova",
    "Mercer",
    "Wright",
    "Sharma",
    "Kowalski",
    "Tanaka",
    "Silva",
    "Hassan",
    "Jensen",
)
DEPARTMENTS = (
    "Engineering",
    "Product",
    "Finance",
    "People Ops",
    "Sales",
    "Security",
    "Design",
    "Data Platform",
)
DEPT_ALIASES = {
    "Engineering": "Information Technology",
    "People Ops": "Human Resources",
    "Data Platform": "Enterprise Data",
    "Design": "Product Design",
}
LOCATIONS = ("Austin, TX", "San Francisco, CA", "New York, NY", "London, UK", "Remote")

CATEGORY_SHARES = (
    ("clean_match", 0.75),
    ("salary_mismatch", 0.05),
    ("department_mismatch", 0.04),
    ("status_mismatch", 0.03),
    ("missing_employee", 0.03),
    ("duplicate_identity", 0.02),
    ("assignment_discrepancy", 0.03),
    ("email_identity_discrepancy", 0.02),
    ("other_inconsistency", 0.03),
)

ENTERPRISE_VALIDATION_RULES = [
    ("VAL-001", "Missing Employee ID", "COMPLETENESS", "CRITICAL", "employee_number", {}),
    ("VAL-002", "Duplicate Employee ID", "CONSISTENCY", "CRITICAL", "employee_number", {}),
    ("VAL-003", "Missing Employee Name", "COMPLETENESS", "HIGH", "full_name", {}),
    ("VAL-004", "Invalid Email Format", "FORMAT", "MEDIUM", "email", {}),
    ("VAL-005", "Invalid Employment Status", "BUSINESS_RULE", "HIGH", "employment_status", {}),
    ("VAL-006", "Missing Hire Date", "COMPLETENESS", "HIGH", "hire_date", {}),
    ("VAL-007", "Invalid Effective Date", "CONSISTENCY", "MEDIUM", "effective_date", {}),
    ("VAL-008", "Missing Salary", "COMPLETENESS", "HIGH", "salary_amount", {}),
    ("VAL-009", "Negative Salary", "BUSINESS_RULE", "CRITICAL", "salary_amount", {}),
    ("VAL-010", "Invalid Assignment Status", "BUSINESS_RULE", "MEDIUM", "assignment_status", {}),
    ("VAL-011", "Missing Primary Assignment", "COMPLETENESS", "HIGH", "is_primary", {}),
    (
        "VAL-012",
        "Overlapping Primary Assignments",
        "CONSISTENCY",
        "HIGH",
        "is_primary",
        {"allow_same_day_transition": False},
    ),
    (
        "VAL-013",
        "Terminated Employee With Active Assignment",
        "BUSINESS_RULE",
        "CRITICAL",
        "assignment_status",
        {},
    ),
    (
        "VAL-014",
        "Invalid Assignment Effective Dates",
        "CONSISTENCY",
        "MEDIUM",
        "effective_end_date",
        {},
    ),
    (
        "VAL-015",
        "Invalid Manager Hierarchy",
        "CONSISTENCY",
        "MEDIUM",
        "manager_employee_number",
        {},
    ),
    ("VAL-016", "Zero Salary or Missing Currency", "BUSINESS_RULE", "HIGH", "salary_amount", {}),
    (
        "VAL-017",
        "Salary Currency Inconsistency",
        "CONSISTENCY",
        "LOW",
        "salary_currency",
        {"allow_dominant_fallback": True},
    ),
    (
        "VAL-018",
        "Compensation Outlier (MAD)",
        "BUSINESS_RULE",
        "MEDIUM",
        "salary_amount",
        {"min_sample_size": 5, "z_threshold": 3.5},
    ),
]


def assign_deterministic_categories(total_employees: int, seed: int) -> list[str]:
    """Build a deterministic, shuffled category list matching CATEGORY_SHARES."""
    counts: list[tuple[str, int]] = []
    assigned = 0
    for name, share in CATEGORY_SHARES[:-1]:
        cnt = int(total_employees * share)
        counts.append((name, cnt))
        assigned += cnt
    counts.append((CATEGORY_SHARES[-1][0], max(0, total_employees - assigned)))

    categories: list[str] = []
    for name, cnt in counts:
        categories.extend([name] * cnt)
    rng = random.Random(seed)
    rng.shuffle(categories)
    return categories


def generate_source_payloads(
    total_employees: int, seed: int
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, int],
    list[dict[str, Any]],
]:
    """
    Generate independent Source A (Oracle Fusion-style) and Source B (Generic HRIS)
    raw payloads with deterministic anomaly seeding and a ground-truth anomaly manifest.
    """
    categories = assign_deterministic_categories(total_employees, seed)
    rng = random.Random(seed + 1000)
    oracle_items: list[dict[str, Any]] = []
    hris_employees: list[dict[str, Any]] = []
    hris_assignments: list[dict[str, Any]] = []
    seeded_counts: Counter[str] = Counter()
    manifest: list[dict[str, Any]] = []

    base_hire = date(2019, 1, 1)
    for idx, cat in enumerate(categories):
        seeded_counts[cat] += 1
        emp_num = f"NSG-{idx + 1:06d}"
        fn = FIRST_NAMES[(idx + rng.randint(0, 3)) % len(FIRST_NAMES)]
        ln = LAST_NAMES[(idx * 3 + rng.randint(0, 3)) % len(LAST_NAMES)]
        # Disambiguate missing_employee names so unrelated missing people do not
        # falsely collide on full_name during cross-source identity resolution.
        if cat == "missing_employee":
            ln = f"{ln}-{idx + 1}"
        full_name = f"{fn} {ln}"
        email = f"{fn.lower()}.{ln.lower()}.{idx + 1}@northstar.example.test"
        dept = DEPARTMENTS[idx % len(DEPARTMENTS)]
        location = LOCATIONS[idx % len(LOCATIONS)]
        hire_dt = base_hire + timedelta(days=idx % 1800)
        eff_dt = date(2024, 1, 1) + timedelta(days=idx % 180)
        salary = Decimal(str(rng.randint(70, 185) * 1000)) + Decimal("0.00")
        currency = "USD"
        status_a = "ACTIVE"
        status_b = "ACTIVE"
        dept_b = dept
        salary_b = salary
        email_b = email
        asg_status_a = "ACTIVE"
        asg_start_a = hire_dt
        asg_end_a: date | None = None
        is_primary_a = True
        mgr_num_b = f"NSG-{max(1, (idx // 10) * 10):06d}" if idx > 0 and idx % 10 != 0 else ""

        include_a = True
        include_b = True
        duplicate_b = False

        if cat == "salary_mismatch":
            salary_b = salary + Decimal("7500.00")
            manifest.append(
                {
                    "employee_number": emp_num,
                    "source": "CROSS_SOURCE",
                    "category": "SALARY_MISMATCH",
                    "expected_mechanism": "RECONCILIATION",
                    "expected_code": "SALARY_MISMATCH",
                    "seed": seed,
                }
            )
        elif cat == "department_mismatch":
            dept_b = DEPT_ALIASES.get(dept, f"{dept} Global")
            manifest.append(
                {
                    "employee_number": emp_num,
                    "source": "CROSS_SOURCE",
                    "category": "DEPARTMENT_MISMATCH",
                    "expected_mechanism": "RECONCILIATION",
                    "expected_code": "FIELD_MISMATCH",
                    "seed": seed,
                }
            )
        elif cat == "status_mismatch":
            status_b = "TERMINATED" if idx % 2 == 0 else "ON_LEAVE"
            manifest.append(
                {
                    "employee_number": emp_num,
                    "source": "CROSS_SOURCE",
                    "category": "STATUS_MISMATCH",
                    "expected_mechanism": "RECONCILIATION",
                    "expected_code": "STATUS_MISMATCH",
                    "seed": seed,
                }
            )
        elif cat == "missing_employee":
            if idx % 2 == 0:
                include_b = False
                manifest.append(
                    {
                        "employee_number": emp_num,
                        "source": "SOURCE_A_ONLY",
                        "category": "MISSING_IN_SOURCE_B",
                        "expected_mechanism": "RECONCILIATION",
                        "expected_code": "MISSING_IN_SOURCE_B",
                        "seed": seed,
                    }
                )
            else:
                include_a = False
                manifest.append(
                    {
                        "employee_number": emp_num,
                        "source": "SOURCE_B_ONLY",
                        "category": "MISSING_IN_SOURCE_A",
                        "expected_mechanism": "RECONCILIATION",
                        "expected_code": "MISSING_IN_SOURCE_A",
                        "seed": seed,
                    }
                )
        elif cat == "duplicate_identity":
            duplicate_b = True
            manifest.append(
                {
                    "employee_number": emp_num,
                    "source": "SOURCE_B",
                    "category": "DUPLICATE_IDENTITY",
                    "expected_mechanism": "VALIDATION",
                    "expected_code": "VAL-002",
                    "seed": seed,
                }
            )
        elif cat == "assignment_discrepancy":
            sub = idx % 3
            if sub == 0:
                is_primary_a = False
                expected_val = "VAL-011"
            elif sub == 1:
                asg_end_a = hire_dt - timedelta(days=30)
                expected_val = "VAL-014"
            else:
                asg_status_a = "SUSPENDED_LEGACY"
                mgr_num_b = "NSG-UNKNOWN-999"
                expected_val = "VAL-010"
            manifest.append(
                {
                    "employee_number": emp_num,
                    "source": "SOURCE_A",
                    "category": "ASSIGNMENT_MISMATCH",
                    "expected_mechanism": "VALIDATION",
                    "expected_code": expected_val,
                    "seed": seed,
                }
            )
        elif cat == "email_identity_discrepancy":
            sub = idx % 3
            if sub == 0:
                email_b = f"invalid_email_{idx + 1}"
                manifest.append(
                    {
                        "employee_number": emp_num,
                        "source": "SOURCE_B",
                        "category": "EMAIL_IDENTITY_MISMATCH",
                        "expected_mechanism": "VALIDATION",
                        "expected_code": "VAL-004",
                        "seed": seed,
                    }
                )
            elif sub == 1:
                email_b = f"{fn[0].lower()}.{ln.lower()}.{idx + 1}@northstar.example.test"
                manifest.append(
                    {
                        "employee_number": emp_num,
                        "source": "CROSS_SOURCE",
                        "category": "EMAIL_IDENTITY_MISMATCH",
                        "expected_mechanism": "RECONCILIATION",
                        "expected_code": "FIELD_MISMATCH",
                        "seed": seed,
                    }
                )
            else:
                email_b = email.upper()
                manifest.append(
                    {
                        "employee_number": emp_num,
                        "source": "CROSS_SOURCE",
                        "category": "EMAIL_IDENTITY_MISMATCH",
                        "expected_mechanism": "NORMALIZED_NO_ALERT",
                        "expected_code": "CASE_INSENSITIVE_EQUIVALENT",
                        "seed": seed,
                    }
                )
        elif cat == "other_inconsistency":
            sub = idx % 4
            if sub == 0:
                salary_b = Decimal("-2500.00")
                expected_val = "VAL-009"
            elif sub == 1:
                salary_b = None
                expected_val = "VAL-008"
            elif sub == 2:
                status_b = "PENDING_UNKNOWN"
                expected_val = "VAL-005"
            else:
                salary = Decimal("950000.00")
                salary_b = salary
                expected_val = "VAL-018"
            manifest.append(
                {
                    "employee_number": emp_num,
                    "source": "SOURCE_B",
                    "category": "OTHER_VALIDATION_ISSUE",
                    "expected_mechanism": "VALIDATION",
                    "expected_code": expected_val,
                    "seed": seed,
                }
            )

        if include_a:
            ora_ext = f"ORA-{idx + 1:06d}"
            oracle_items.append(
                {
                    "PersonId": ora_ext,
                    "PersonNumber": emp_num,
                    "FirstName": fn,
                    "LastName": ln,
                    "DisplayName": full_name,
                    "WorkEmail": email,
                    "HireDate": hire_dt.isoformat(),
                    "EffectiveStartDate": eff_dt.isoformat(),
                    "DepartmentName": dept,
                    "AssignmentStatus": status_a,
                    "SalaryAmount": str(salary),
                    "CurrencyCode": currency,
                    "assignments": [
                        {
                            "AssignmentId": f"ORA-ASG-{idx + 1:06d}",
                            "AssignmentNumber": f"E{idx + 1:06d}-1",
                            "AssignmentStatus": asg_status_a,
                            "JobTitle": f"{dept} Specialist",
                            "DepartmentName": dept,
                            "LegalEntityName": f"{DEFAULT_ORG_NAME} US",
                            "LocationName": location,
                            "EffectiveStartDate": asg_start_a.isoformat(),
                            "EffectiveEndDate": asg_end_a.isoformat() if asg_end_a else None,
                            "PrimaryFlag": is_primary_a,
                        }
                    ],
                }
            )

        if include_b:
            hris_ext = f"HRIS-{idx + 1:06d}"
            hris_employees.append(
                {
                    "external_record_id": hris_ext,
                    "employee_number": emp_num,
                    "first_name": fn,
                    "last_name": ln,
                    "full_name": full_name,
                    "email": email_b,
                    "employment_status": status_b,
                    "hire_date": hire_dt.isoformat(),
                    "effective_date": eff_dt.isoformat(),
                    "department": dept_b,
                    "salary_amount": str(salary_b) if salary_b is not None else None,
                    "salary_currency": currency,
                }
            )
            hris_assignments.append(
                {
                    "external_assignment_id": f"HRIS-ASG-{idx + 1:06d}",
                    "employee_external_id": hris_ext,
                    "assignment_number": f"A-{emp_num}",
                    "assignment_status": "ACTIVE",
                    "job_title": f"{dept_b} Engineer"
                    if dept == "Engineering"
                    else f"{dept_b} Lead",
                    "department": dept_b,
                    "legal_employer": f"{DEFAULT_ORG_NAME} Global",
                    "location": location,
                    "manager_employee_number": mgr_num_b,
                    "effective_start_date": hire_dt.isoformat(),
                    "is_primary": True,
                }
            )
            if duplicate_b:
                dup_ext = f"HRIS-DUP-{idx + 1:06d}"
                hris_employees.append(
                    {
                        "external_record_id": dup_ext,
                        "employee_number": emp_num,
                        "first_name": fn,
                        "last_name": ln,
                        "full_name": full_name,
                        "email": email,
                        "employment_status": "ACTIVE",
                        "hire_date": hire_dt.isoformat(),
                        "effective_date": eff_dt.isoformat(),
                        "department": dept,
                        "salary_amount": str(salary),
                        "salary_currency": currency,
                    }
                )
                hris_assignments.append(
                    {
                        "external_assignment_id": f"HRIS-DUP-ASG-{idx + 1:06d}",
                        "employee_external_id": dup_ext,
                        "assignment_number": f"A-DUP-{emp_num}",
                        "assignment_status": "ACTIVE",
                        "job_title": f"{dept} Specialist",
                        "department": dept,
                        "legal_employer": f"{DEFAULT_ORG_NAME} Global",
                        "location": location,
                        "manager_employee_number": mgr_num_b,
                        "effective_start_date": hire_dt.isoformat(),
                        "is_primary": True,
                    }
                )

    return oracle_items, hris_employees, hris_assignments, dict(seeded_counts), manifest


def evaluate_anomaly_manifest(
    organization: Organization,
    recon_job,
    manifest: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare ground-truth anomaly manifest against actual DB detections."""
    detected_vals = set(
        ValidationResult.objects.filter(organization=organization).values_list(
            "employee_identifier", "rule__rule_code"
        )
    )
    detected_recons = set(
        ReconciliationResult.objects.filter(organization=organization, job=recon_job).values_list(
            "employee_identifier", "mismatch_type"
        )
    )

    by_category: dict[str, dict[str, int]] = {}
    undetected_samples: list[dict[str, Any]] = []

    for entry in manifest:
        cat = entry["category"]
        bucket = by_category.setdefault(
            cat, {"seeded": 0, "detected": 0, "undetected": 0, "normalized_expected_no_alert": 0}
        )
        bucket["seeded"] += 1

        mech = entry["expected_mechanism"]
        if mech == "NORMALIZED_NO_ALERT":
            bucket["normalized_expected_no_alert"] += 1
            continue

        key = (entry["employee_number"], entry["expected_code"])
        found = key in detected_vals if mech == "VALIDATION" else key in detected_recons
        if found:
            bucket["detected"] += 1
        else:
            bucket["undetected"] += 1
            if len(undetected_samples) < 10:
                undetected_samples.append(entry)

    total_detectable = sum(
        b["seeded"] - b["normalized_expected_no_alert"] for b in by_category.values()
    )
    total_detected = sum(b["detected"] for b in by_category.values())
    recall = round((total_detected / total_detectable) * 100.0, 2) if total_detectable else 100.0

    return {
        "total_manifest_entries": len(manifest),
        "total_detectable_anomalies": total_detectable,
        "total_detected": total_detected,
        "overall_recall_pct": recall,
        "by_category": by_category,
        "undetected_samples": undetected_samples,
    }


@transaction.atomic
def bulk_upsert_extraction(
    organization: Organization,
    data_source: DataSource,
    extraction: ExtractionResult,
) -> SyncCounts:
    """
    Bulk-optimized idempotent upsert of normalized Employee and Assignment payloads
    produced by connector normalization, preserving SyncCounts semantics.
    """
    now = timezone.now()
    counts = SyncCounts(extracted=len(extraction.employees))
    compare_fields = (
        "employee_number",
        "first_name",
        "last_name",
        "full_name",
        "email",
        "employment_status",
        "hire_date",
        "effective_date",
        "department",
        "salary_amount",
        "salary_currency",
    )

    existing_emps = {
        e.external_record_id: e
        for e in Employee.objects.filter(organization=organization, data_source=data_source)
    }

    to_create_emps: list[Employee] = []
    to_update_emps: list[Employee] = []
    emp_by_ext: dict[str, Employee] = dict(existing_emps)

    for item in extraction.employees:
        ext_id = item["external_record_id"]
        existing = existing_emps.get(ext_id)
        if existing is None:
            emp = Employee(
                organization=organization,
                data_source=data_source,
                external_record_id=ext_id,
                synced_at=now,
                **{f: item[f] for f in compare_fields},
            )
            to_create_emps.append(emp)
            emp_by_ext[ext_id] = emp
            counts.created += 1
        else:
            changed = any(getattr(existing, f) != item[f] for f in compare_fields)
            if changed:
                for f in compare_fields:
                    setattr(existing, f, item[f])
                existing.synced_at = now
                to_update_emps.append(existing)
                counts.updated += 1
            else:
                counts.unchanged += 1

    if to_create_emps:
        created_objs = Employee.objects.bulk_create(to_create_emps, batch_size=2000)
        for emp in created_objs:
            emp_by_ext[emp.external_record_id] = emp
    if to_update_emps:
        Employee.objects.bulk_update(
            to_update_emps, [*compare_fields, "synced_at"], batch_size=2000
        )

    existing_asgs = {
        a.external_assignment_id: a
        for a in Assignment.objects.filter(organization=organization, data_source=data_source)
    }
    asg_fields = (
        "employee",
        "assignment_number",
        "assignment_status",
        "job_title",
        "department",
        "legal_employer",
        "location",
        "manager_employee_number",
        "effective_start_date",
        "effective_end_date",
        "is_primary",
    )
    to_create_asgs: list[Assignment] = []
    to_update_asgs: list[Assignment] = []

    for asg_item in extraction.assignments:
        emp = emp_by_ext.get(asg_item["employee_external_id"])
        if not emp:
            counts.assignments_skipped += 1
            continue
        asg_ext_id = asg_item["external_assignment_id"]
        existing_asg = existing_asgs.get(asg_ext_id)
        payload = {
            "employee": emp,
            "assignment_number": asg_item["assignment_number"],
            "assignment_status": asg_item["assignment_status"],
            "job_title": asg_item["job_title"],
            "department": asg_item["department"],
            "legal_employer": asg_item.get("legal_employer", ""),
            "location": asg_item["location"],
            "manager_employee_number": asg_item.get("manager_employee_number", ""),
            "effective_start_date": asg_item["effective_start_date"],
            "effective_end_date": asg_item.get("effective_end_date"),
            "is_primary": asg_item["is_primary"],
        }
        if existing_asg is None:
            to_create_asgs.append(
                Assignment(
                    organization=organization,
                    data_source=data_source,
                    external_assignment_id=asg_ext_id,
                    **payload,
                )
            )
        else:
            changed = any(getattr(existing_asg, k) != v for k, v in payload.items())
            if changed:
                for k, v in payload.items():
                    setattr(existing_asg, k, v)
                to_update_asgs.append(existing_asg)

    if to_create_asgs:
        Assignment.objects.bulk_create(to_create_asgs, batch_size=2000)
    if to_update_asgs:
        Assignment.objects.bulk_update(to_update_asgs, list(asg_fields), batch_size=2000)

    return counts


def _ingest_source_a_oracle(
    org: Organization,
    source_a: DataSource,
    oracle_items: list[dict[str, Any]],
    chunk_size: int = 2000,
) -> tuple[SyncCounts, float, float]:
    connector = OracleFusionHCMConnector()
    t_norm = 0.0
    t_ing = 0.0
    total_counts = SyncCounts()
    started_at = timezone.now()

    for start in range(0, len(oracle_items), chunk_size):
        chunk = oracle_items[start : start + chunk_size]
        t0 = time.perf_counter()
        emps, asgs = connector._normalize_page_items(chunk)
        t_norm += time.perf_counter() - t0

        extraction = ExtractionResult(
            success=True,
            employees=emps,
            assignments=asgs,
            pages_fetched=1,
            mode="mock_oracle_rest",
        )
        t1 = time.perf_counter()
        counts = bulk_upsert_extraction(org, source_a, extraction)
        t_ing += time.perf_counter() - t1

        total_counts.extracted += counts.extracted
        total_counts.created += counts.created
        total_counts.updated += counts.updated
        total_counts.unchanged += counts.unchanged
        total_counts.failed += counts.failed
        total_counts.assignments_skipped += counts.assignments_skipped

    completed_at = timezone.now()
    source_a.connection_status = DataSource.ConnectionStatus.CONNECTED
    source_a.last_synced_at = completed_at
    source_a.save(update_fields=["connection_status", "last_synced_at", "updated_at"])

    IntegrationExecution.objects.create(
        organization=org,
        data_source=source_a,
        status=IntegrationExecution.Status.SUCCESS,
        started_at=started_at,
        completed_at=completed_at,
        duration_ms=max(1, int((t_norm + t_ing) * 1000)),
        records_extracted=total_counts.extracted,
        records_created=total_counts.created,
        records_updated=total_counts.updated,
        records_unchanged=total_counts.unchanged,
        records_processed=total_counts.extracted,
        records_failed=total_counts.failed,
        metadata_json={"mode": "synthetic_oracle_adapter", "chunk_size": chunk_size},
    )
    return total_counts, t_norm, t_ing


def _ingest_source_b_hris(
    org: Organization,
    source_b: DataSource,
    hris_employees: list[dict[str, Any]],
    hris_assignments: list[dict[str, Any]],
    chunk_size: int = 2000,
) -> tuple[SyncCounts, float, float]:
    connector = MockHRISConnector()
    t_norm = 0.0
    t_ing = 0.0
    total_counts = SyncCounts()
    started_at = timezone.now()

    asgs_by_emp: dict[str, list[dict[str, Any]]] = {}
    for asg in hris_assignments:
        asgs_by_emp.setdefault(asg["employee_external_id"], []).append(asg)

    original_cfg = dict(source_b.config_json or {})
    try:
        for start in range(0, len(hris_employees), chunk_size):
            emp_chunk = hris_employees[start : start + chunk_size]
            asg_chunk = []
            for emp in emp_chunk:
                asg_chunk.extend(asgs_by_emp.get(emp["external_record_id"], []))

            source_b.config_json = {
                **original_cfg,
                "mock_employees": emp_chunk,
                "mock_assignments": asg_chunk,
            }
            t0 = time.perf_counter()
            extraction = connector.extract_records(source_b)
            t_norm += time.perf_counter() - t0

            t1 = time.perf_counter()
            counts = bulk_upsert_extraction(org, source_b, extraction)
            t_ing += time.perf_counter() - t1

            total_counts.extracted += counts.extracted
            total_counts.created += counts.created
            total_counts.updated += counts.updated
            total_counts.unchanged += counts.unchanged
            total_counts.failed += counts.failed
            total_counts.assignments_skipped += counts.assignments_skipped
    finally:
        source_b.config_json = original_cfg

    completed_at = timezone.now()
    source_b.connection_status = DataSource.ConnectionStatus.CONNECTED
    source_b.last_synced_at = completed_at
    source_b.save(update_fields=["connection_status", "last_synced_at", "updated_at"])

    IntegrationExecution.objects.create(
        organization=org,
        data_source=source_b,
        status=IntegrationExecution.Status.SUCCESS,
        started_at=started_at,
        completed_at=completed_at,
        duration_ms=max(1, int((t_norm + t_ing) * 1000)),
        records_extracted=total_counts.extracted,
        records_created=total_counts.created,
        records_updated=total_counts.updated,
        records_unchanged=total_counts.unchanged,
        records_processed=total_counts.extracted,
        records_failed=total_counts.failed,
        metadata_json={"mode": "mock_hris_chunked", "chunk_size": chunk_size},
    )
    return total_counts, t_norm, t_ing


def reset_enterprise_demo(org_name: str = DEFAULT_ORG_NAME) -> int:
    """Safely delete only the synthetic demo organization matching org_name and industry."""
    slug = slugify(org_name) or "northstar-global-enterprises"
    qs = Organization.objects.filter(slug=slug, industry=DEMO_ORG_INDUSTRY)
    count = qs.count()
    qs.delete()
    return count


def run_enterprise_demo(
    *,
    employees: int = 20000,
    seed: int = 42,
    org_name: str = DEFAULT_ORG_NAME,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute the full end-to-end synthetic enterprise HR demo pipeline."""
    total_employees = max(1, employees)
    slug = slugify(org_name) or "northstar-global-enterprises"

    tracemalloc.start()
    t_gen_start = time.perf_counter()
    oracle_items, hris_employees, hris_assignments, seeded_counts, manifest = (
        generate_source_payloads(total_employees, seed)
    )
    t_gen = time.perf_counter() - t_gen_start

    if dry_run:
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return {
            "dry_run": True,
            "org_name": org_name,
            "slug": slug,
            "seed": seed,
            "requested_employees": total_employees,
            "source_a_records": len(oracle_items),
            "source_b_records": len(hris_employees),
            "source_b_assignments": len(hris_assignments),
            "seeded_distribution": seeded_counts,
            "generation_seconds": round(t_gen, 3),
            "peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
        }

    org, _ = Organization.objects.get_or_create(
        slug=slug,
        defaults={
            "name": org_name,
            "industry": DEMO_ORG_INDUSTRY,
            "plan_tier": Organization.PlanTier.ENTERPRISE,
        },
    )
    demo_user, u_created = User.objects.get_or_create(
        username=f"demo_{slug.replace('-', '_')[:24]}",
        defaults={
            "email": f"demo@{slug}.example.test",
            "first_name": "Northstar",
            "last_name": "Admin",
            "organization": org,
            "role": User.Role.ADMIN,
        },
    )
    if u_created:
        if not settings.DEBUG and os.getenv("ALLOW_DEMO_ACCOUNT_INIT", "").lower() not in (
            "1",
            "true",
            "yes",
        ):
            demo_user.set_unusable_password()
        else:
            env_pw = os.getenv("DEMO_ADMIN_PASSWORD", "").strip()
            demo_user.set_password(env_pw or secrets.token_urlsafe(16))
        demo_user.save()

    source_a, _ = DataSource.objects.get_or_create(
        organization=org,
        name=SOURCE_A_NAME,
        defaults={
            "source_type": DataSource.SourceType.ORACLE_FUSION_HCM,
            "auth_type": DataSource.AuthType.ENV_CREDENTIALS,
            "credential_env_prefix": "ORACLE_HCM",
            "config_json": {"mock_mode": True, "read_only": True, "synthetic_demo": True},
        },
    )
    source_b, _ = DataSource.objects.get_or_create(
        organization=org,
        name=SOURCE_B_NAME,
        defaults={
            "source_type": DataSource.SourceType.MOCK_HRIS,
            "auth_type": DataSource.AuthType.NONE,
            "config_json": {"synthetic_demo": True},
        },
    )

    for code, name, cat, sev, field, cfg in ENTERPRISE_VALIDATION_RULES:
        ValidationRule.objects.get_or_create(
            organization=org,
            rule_code=code,
            defaults={
                "name": name,
                "category": cat,
                "severity": sev,
                "target_field": field,
                "rule_config_json": cfg,
            },
        )

    counts_a, norm_a_s, ing_a_s = _ingest_source_a_oracle(org, source_a, oracle_items)
    counts_b, norm_b_s, ing_b_s = _ingest_source_b_hris(
        org, source_b, hris_employees, hris_assignments
    )

    t_val_start = time.perf_counter()
    val_summary = run_validation_scan(org, actor=demo_user)
    t_val = time.perf_counter() - t_val_start

    t_rec_start = time.perf_counter()
    recon_job = run_reconciliation(
        org, source_a, source_b, actor=demo_user, name="Northstar Oracle vs HRIS Reconciliation"
    )
    t_rec = time.perf_counter() - t_rec_start

    # Create representative AIInvestigations from real detected findings (idempotent)
    if not AIInvestigation.objects.filter(organization=org).exists():
        sample_targets: list[tuple[str, str, str]] = []
        top_sal = (
            ReconciliationResult.objects.filter(
                organization=org, job=recon_job, mismatch_type="SALARY_MISMATCH"
            )
            .values_list("employee_identifier", flat=True)
            .first()
        )
        if top_sal:
            sample_targets.append((f"Salary Discrepancy for {top_sal}", top_sal, "SALARY_MISMATCH"))
        top_status = (
            ReconciliationResult.objects.filter(
                organization=org, job=recon_job, mismatch_type="STATUS_MISMATCH"
            )
            .values_list("employee_identifier", flat=True)
            .first()
        )
        if top_status:
            sample_targets.append(
                (
                    f"Employment Status Desync for {top_status}",
                    top_status,
                    "EMPLOYMENT_STATUS_MISMATCH",
                )
            )
        top_dup = (
            ValidationResult.objects.filter(organization=org, rule__rule_code="VAL-002")
            .values_list("employee_identifier", flat=True)
            .first()
        )
        if top_dup:
            sample_targets.append(
                (f"Duplicate Identity Detected for {top_dup}", top_dup, "DUPLICATE_EMPLOYEE")
            )

        for title, target_id, issue_type in sample_targets:
            evidence = gather_investigation_evidence(org, "RECONCILIATION_RESULT", target_id)
            analysis = GeminiInvestigationService.analyze_issue(
                title, evidence, issue_type=issue_type
            )
            AIInvestigation.objects.create(
                organization=org,
                title=title,
                target_type=AIInvestigation.TargetType.RECONCILIATION_RESULT,
                target_id=target_id,
                issue_type=analysis["issue_type"],
                severity=analysis["severity"],
                confidence=analysis["confidence"],
                prompt_summary=title,
                investigation_summary=analysis["investigation_summary"],
                status=analysis["status"],
                model_used=analysis["model_used"],
                confirmed_facts_json=analysis["confirmed_facts"],
                possible_causes_json=analysis["possible_causes"],
                evidence_references_json=analysis["evidence_references"],
                recommended_actions_json=analysis["recommended_actions"],
                technical_report_markdown=analysis["technical_report_markdown"],
                requested_by=demo_user,
            )

    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    rule_counts: dict[str, int] = {}
    for code in ValidationResult.objects.filter(organization=org).values_list(
        "rule__rule_code", flat=True
    ):
        rule_counts[code] = rule_counts.get(code, 0) + 1

    recon_by_type: dict[str, int] = {}
    for mt in ReconciliationResult.objects.filter(organization=org, job=recon_job).values_list(
        "mismatch_type", flat=True
    ):
        recon_by_type[mt] = recon_by_type.get(mt, 0) + 1

    quality_scores = calculate_quality_scores(org)
    anomaly_audit = evaluate_anomaly_manifest(org, recon_job, manifest)

    AuditLog.objects.create(
        organization=org,
        actor=demo_user,
        action="ENTERPRISE_DEMO_GENERATED",
        resource_type="Organization",
        resource_id=str(org.id),
        details_json={"employees": total_employees, "seed": seed},
    )

    return {
        "dry_run": False,
        "organization_id": str(org.id),
        "org_name": org.name,
        "slug": org.slug,
        "seed": seed,
        "requested_employees": total_employees,
        "seeded_distribution": seeded_counts,
        "source_a": {
            "name": source_a.name,
            "extracted": counts_a.extracted,
            "created": counts_a.created,
            "updated": counts_a.updated,
            "unchanged": counts_a.unchanged,
        },
        "source_b": {
            "name": source_b.name,
            "extracted": counts_b.extracted,
            "created": counts_b.created,
            "updated": counts_b.updated,
            "unchanged": counts_b.unchanged,
        },
        "database_totals": {
            "employees": Employee.objects.filter(organization=org).count(),
            "assignments": Assignment.objects.filter(organization=org).count(),
            "validation_results": ValidationResult.objects.filter(organization=org).count(),
            "employee_matches": EmployeeMatch.objects.filter(organization=org).count(),
            "reconciliation_results": ReconciliationResult.objects.filter(
                organization=org, job=recon_job
            ).count(),
            "ai_investigations": AIInvestigation.objects.filter(organization=org).count(),
            "executions": IntegrationExecution.objects.filter(organization=org).count(),
        },
        "validation_summary": val_summary,
        "validation_by_rule": rule_counts,
        "reconciliation_summary": {
            "total_compared": recon_job.total_compared,
            "matched_count": recon_job.matched_count,
            "mismatch_count": recon_job.mismatch_count,
            "missing_in_a_count": recon_job.missing_in_a_count,
            "missing_in_b_count": recon_job.missing_in_b_count,
            "duplicate_count": recon_job.duplicate_count,
            "by_mismatch_type": recon_by_type,
        },
        "quality_scores": quality_scores,
        "anomaly_audit": anomaly_audit,
        "timings_seconds": {
            "generation": round(t_gen, 3),
            "normalization": round(norm_a_s + norm_b_s, 3),
            "ingestion": round(ing_a_s + ing_b_s, 3),
            "validation": round(t_val, 3),
            "reconciliation": round(t_rec, 3),
        },
        "peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
    }
