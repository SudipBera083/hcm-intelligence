import os
import secrets
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Organization, User
from apps.employees.models import Assignment, Employee
from apps.integrations.models import AuditLog, DataSource, IntegrationExecution
from apps.quality.models import (
    AIInvestigation,
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)


class Command(BaseCommand):
    help = "Seeds synthetic demo organization, data sources, employees, and quality records."

    def add_arguments(self, parser):
        parser.add_argument(
            "--allow-non-debug",
            action="store_true",
            help="Explicitly allow demo seeding when DJANGO_DEBUG=False.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG and not options.get("allow_non_debug"):
            raise CommandError(
                "Refusing to seed demo account when DJANGO_DEBUG=False without --allow-non-debug."
            )

        org, _ = Organization.objects.get_or_create(
            slug="acme-hr-tech",
            defaults={
                "name": "Acme HR Tech",
                "industry": "HR Technology",
                "plan_tier": Organization.PlanTier.ENTERPRISE,
            },
        )

        user, created = User.objects.get_or_create(
            username="demo",
            defaults={
                "email": "demo@hcmintelligence.io",
                "first_name": "Alex",
                "last_name": "Rivera",
                "organization": org,
                "role": User.Role.ADMIN,
                "job_title": "Head of HR Data Engineering",
            },
        )
        if created:
            env_pw = os.getenv("DEMO_USER_PASSWORD", "").strip()
            generated_pw = env_pw or secrets.token_urlsafe(16)
            user.set_password(generated_pw)
            user.save()
            if env_pw:
                self.stdout.write("Configured demo user 'demo' using DEMO_USER_PASSWORD.")
            else:
                self.stdout.write(f"Generated one-time local password for 'demo': {generated_pw}")

        now = timezone.now()

        src_workday, _ = DataSource.objects.get_or_create(
            organization=org,
            name="Mock Workday HRIS",
            defaults={
                "source_type": DataSource.SourceType.MOCK_HRIS,
                "auth_type": DataSource.AuthType.NONE,
                "connection_status": DataSource.ConnectionStatus.CONNECTED,
                "last_synced_at": now - timedelta(minutes=18),
                "config_json": {"region": "us-east", "mode": "synthetic"},
            },
        )

        src_bamboo, _ = DataSource.objects.get_or_create(
            organization=org,
            name="Mock BambooHR",
            defaults={
                "source_type": DataSource.SourceType.MOCK_HRIS,
                "auth_type": DataSource.AuthType.NONE,
                "connection_status": DataSource.ConnectionStatus.CONNECTED,
                "last_synced_at": now - timedelta(minutes=24),
                "config_json": {"region": "us-west", "mode": "synthetic"},
            },
        )

        src_oracle, _ = DataSource.objects.get_or_create(
            organization=org,
            name="Oracle Fusion HCM (Sandbox)",
            defaults={
                "source_type": DataSource.SourceType.ORACLE_FUSION_HCM,
                "auth_type": DataSource.AuthType.ENV_CREDENTIALS,
                "credential_env_prefix": "ORACLE_HCM",
                "connection_status": DataSource.ConnectionStatus.UNCONFIGURED,
                "config_json": {"read_only": True},
            },
        )

        # 10 Initial Validation Rules
        rules_spec = [
            ("VAL-001", "Missing Employee ID", "COMPLETENESS", "CRITICAL", "employee_number"),
            ("VAL-002", "Duplicate Employee ID", "CONSISTENCY", "CRITICAL", "employee_number"),
            ("VAL-003", "Missing Employee Name", "COMPLETENESS", "HIGH", "full_name"),
            ("VAL-004", "Invalid Email Format", "FORMAT", "MEDIUM", "email"),
            ("VAL-005", "Invalid Employment Status", "BUSINESS_RULE", "HIGH", "employment_status"),
            ("VAL-006", "Missing Hire Date", "COMPLETENESS", "HIGH", "hire_date"),
            ("VAL-007", "Invalid Effective Date", "CONSISTENCY", "MEDIUM", "effective_date"),
            ("VAL-008", "Missing Salary", "COMPLETENESS", "HIGH", "salary_amount"),
            ("VAL-009", "Negative Salary", "BUSINESS_RULE", "CRITICAL", "salary_amount"),
            (
                "VAL-010",
                "Invalid Assignment Status",
                "BUSINESS_RULE",
                "MEDIUM",
                "assignment_status",
            ),
        ]
        rules = {}
        for code, name, cat, sev, field in rules_spec:
            rule, _ = ValidationRule.objects.get_or_create(
                organization=org,
                rule_code=code,
                defaults={
                    "name": name,
                    "description": f"Validates {field} according to enterprise HR data policy.",
                    "category": cat,
                    "severity": sev,
                    "target_field": field,
                },
            )
            rules[code] = rule

        # Synthetic Employees in Mock Workday HRIS
        workday_records = [
            (
                "WD-1001",
                "EMP-1001",
                "Maya",
                "Lin",
                "maya.lin@example.test",
                "ACTIVE",
                date(2022, 3, 14),
                date(2024, 1, 1),
                "Engineering",
                Decimal("145000.00"),
            ),
            (
                "WD-1002",
                "EMP-1002",
                "Liam",
                "O'Connor",
                "liam.oconnor@example.test",
                "ACTIVE",
                date(2021, 7, 1),
                date(2024, 1, 1),
                "Product",
                Decimal("138000.00"),
            ),
            (
                "WD-1003",
                "EMP-1003",
                "Priya",
                "Nair",
                "priya.nair@example.test",
                "ACTIVE",
                date(2023, 1, 9),
                date(2024, 4, 1),
                "Data Platform",
                Decimal("152000.00"),
            ),
            (
                "WD-1004",
                "EMP-1004",
                "Noah",
                "Patel",
                "noah.patel-invalid-email",
                "ACTIVE",
                date(2022, 11, 20),
                date(2024, 2, 1),
                "Engineering",
                Decimal("129000.00"),
            ),
            (
                "WD-1005",
                "EMP-1005",
                "Sofia",
                "Gomez",
                "sofia.gomez@example.test",
                "ON_LEAVE",
                date(2020, 5, 18),
                date(2024, 6, 1),
                "People Ops",
                Decimal("112000.00"),
            ),
            (
                "WD-1006",
                "EMP-1006",
                "Ethan",
                "Brooks",
                "ethan.brooks@example.test",
                "ACTIVE",
                None,
                date(2024, 3, 1),
                "Finance",
                Decimal("118000.00"),
            ),
            (
                "WD-1007",
                "EMP-1007",
                "Chloe",
                "Kim",
                "chloe.kim@example.test",
                "ACTIVE",
                date(2023, 8, 14),
                date(2024, 1, 1),
                "Design",
                Decimal("-5000.00"),
            ),
            (
                "WD-1008",
                "",
                "Marcus",
                "Vance",
                "marcus.vance@example.test",
                "ACTIVE",
                date(2024, 2, 5),
                date(2024, 2, 5),
                "Sales",
                Decimal("98000.00"),
            ),
            (
                "WD-1009",
                "EMP-1009",
                "Hannah",
                "Alvarez",
                "hannah.alvarez@example.test",
                "PENDING_UNKNOWN",
                date(2024, 4, 1),
                date(2024, 4, 1),
                "Customer Success",
                Decimal("92000.00"),
            ),
            (
                "WD-1010",
                "EMP-1010",
                "Lucas",
                "Chen",
                "lucas.chen@example.test",
                "ACTIVE",
                date(2021, 9, 12),
                date(2024, 1, 1),
                "Security",
                None,
            ),
            (
                "WD-1011",
                "EMP-1011",
                "Zoe",
                "Bennett",
                "zoe.bennett@example.test",
                "TERMINATED",
                date(2019, 6, 3),
                date(2024, 5, 15),
                "Operations",
                Decimal("105000.00"),
            ),
            (
                "WD-1012",
                "EMP-1012",
                "",
                "",
                "anon.emp@example.test",
                "ACTIVE",
                date(2023, 10, 2),
                date(2023, 10, 2),
                "Engineering",
                Decimal("131000.00"),
            ),
        ]

        wd_employees = {}
        for (
            ext_id,
            emp_no,
            fn,
            ln,
            email,
            status_val,
            h_date,
            eff_date,
            dept,
            sal,
        ) in workday_records:
            full = f"{fn} {ln}".strip()
            emp, _ = Employee.objects.get_or_create(
                organization=org,
                data_source=src_workday,
                external_record_id=ext_id,
                defaults={
                    "employee_number": emp_no,
                    "first_name": fn,
                    "last_name": ln,
                    "full_name": full,
                    "email": email,
                    "employment_status": status_val,
                    "hire_date": h_date,
                    "effective_date": eff_date,
                    "department": dept,
                    "salary_amount": sal,
                    "synced_at": now - timedelta(minutes=18),
                },
            )
            wd_employees[ext_id] = emp
            Assignment.objects.get_or_create(
                organization=org,
                data_source=src_workday,
                external_assignment_id=f"ASG-{ext_id}",
                defaults={
                    "employee": emp,
                    "assignment_number": f"A-{emp_no or ext_id}",
                    "assignment_status": "SUSPENDED_LEGACY" if ext_id == "WD-1009" else "ACTIVE",
                    "job_title": f"{dept} Specialist",
                    "department": dept,
                    "location": "San Francisco, CA",
                    "effective_start_date": h_date or date(2024, 1, 1),
                    "is_primary": True,
                },
            )

        # Synthetic Employees in Mock BambooHR (overlapping with intentional mismatches)
        bamboo_records = [
            (
                "BB-1001",
                "EMP-1001",
                "Maya",
                "Lin",
                "maya.lin@example.test",
                "ACTIVE",
                date(2022, 3, 14),
                date(2024, 1, 1),
                "Engineering",
                Decimal("145000.00"),
            ),
            (
                "BB-1002",
                "EMP-1002",
                "Liam",
                "O'Connor",
                "liam.oconnor@example.test",
                "ACTIVE",
                date(2021, 7, 1),
                date(2024, 1, 1),
                "Product Management",
                Decimal("142000.00"),
            ),
            (
                "BB-1003",
                "EMP-1003",
                "Priya",
                "Nair",
                "priya.nair@example.test",
                "ACTIVE",
                date(2023, 1, 9),
                date(2024, 4, 1),
                "Data Platform",
                Decimal("152000.00"),
            ),
            (
                "BB-1005",
                "EMP-1005",
                "Sofia",
                "Gomez",
                "sofia.gomez@example.test",
                "ACTIVE",
                date(2020, 5, 18),
                date(2024, 6, 1),
                "People Ops",
                Decimal("112000.00"),
            ),
            (
                "BB-1006",
                "EMP-1006",
                "Ethan",
                "Brooks",
                "ethan.brooks@example.test",
                "ACTIVE",
                date(2022, 8, 1),
                date(2024, 3, 1),
                "Finance",
                Decimal("118000.00"),
            ),
            (
                "BB-1011",
                "EMP-1011",
                "Zoe",
                "Bennett",
                "zoe.bennett@example.test",
                "ACTIVE",
                date(2019, 6, 3),
                date(2024, 5, 15),
                "Operations",
                Decimal("105000.00"),
            ),
            (
                "BB-1013",
                "EMP-1013",
                "Owen",
                "Wright",
                "owen.wright@example.test",
                "ACTIVE",
                date(2024, 5, 1),
                date(2024, 5, 1),
                "Engineering",
                Decimal("140000.00"),
            ),
            (
                "BB-1013-DUP",
                "EMP-1013",
                "Owen",
                "Wright",
                "owen.wright@example.test",
                "ACTIVE",
                date(2024, 5, 1),
                date(2024, 5, 1),
                "Engineering",
                Decimal("140000.00"),
            ),
        ]
        bb_employees = {}
        for (
            ext_id,
            emp_no,
            fn,
            ln,
            email,
            status_val,
            h_date,
            eff_date,
            dept,
            sal,
        ) in bamboo_records:
            full = f"{fn} {ln}".strip()
            emp, _ = Employee.objects.get_or_create(
                organization=org,
                data_source=src_bamboo,
                external_record_id=ext_id,
                defaults={
                    "employee_number": emp_no,
                    "first_name": fn,
                    "last_name": ln,
                    "full_name": full,
                    "email": email,
                    "employment_status": status_val,
                    "hire_date": h_date,
                    "effective_date": eff_date,
                    "department": dept,
                    "salary_amount": sal,
                    "synced_at": now - timedelta(minutes=24),
                },
            )
            bb_employees[ext_id] = emp

        # Seed ValidationResults if none exist
        if not ValidationResult.objects.filter(organization=org).exists():
            ValidationResult.objects.bulk_create(
                [
                    ValidationResult(
                        organization=org,
                        data_source=src_workday,
                        employee=wd_employees["WD-1004"],
                        rule=rules["VAL-004"],
                        employee_identifier="EMP-1004",
                        severity="MEDIUM",
                        error_description="Email address 'noah.patel-invalid-email' does not match RFC email format.",
                        field_name="email",
                        actual_value="noah.patel-invalid-email",
                    ),
                    ValidationResult(
                        organization=org,
                        data_source=src_workday,
                        employee=wd_employees["WD-1006"],
                        rule=rules["VAL-006"],
                        employee_identifier="EMP-1006",
                        severity="HIGH",
                        error_description="Hire date is missing for active employee record.",
                        field_name="hire_date",
                        actual_value="NULL",
                    ),
                    ValidationResult(
                        organization=org,
                        data_source=src_workday,
                        employee=wd_employees["WD-1007"],
                        rule=rules["VAL-009"],
                        employee_identifier="EMP-1007",
                        severity="CRITICAL",
                        error_description="Salary amount (-5000.00) cannot be negative.",
                        field_name="salary_amount",
                        actual_value="-5000.00",
                    ),
                    ValidationResult(
                        organization=org,
                        data_source=src_workday,
                        employee=wd_employees["WD-1008"],
                        rule=rules["VAL-001"],
                        employee_identifier="WD-1008",
                        severity="CRITICAL",
                        error_description="Primary employee_number is blank.",
                        field_name="employee_number",
                        actual_value="",
                    ),
                    ValidationResult(
                        organization=org,
                        data_source=src_workday,
                        employee=wd_employees["WD-1009"],
                        rule=rules["VAL-005"],
                        employee_identifier="EMP-1009",
                        severity="HIGH",
                        error_description="Employment status 'PENDING_UNKNOWN' is not in allowed enum [ACTIVE, ON_LEAVE, TERMINATED].",
                        field_name="employment_status",
                        actual_value="PENDING_UNKNOWN",
                    ),
                    ValidationResult(
                        organization=org,
                        data_source=src_workday,
                        employee=wd_employees["WD-1010"],
                        rule=rules["VAL-008"],
                        employee_identifier="EMP-1010",
                        severity="HIGH",
                        error_description="Salary amount is missing for active salaried employee.",
                        field_name="salary_amount",
                        actual_value="NULL",
                    ),
                    ValidationResult(
                        organization=org,
                        data_source=src_workday,
                        employee=wd_employees["WD-1012"],
                        rule=rules["VAL-003"],
                        employee_identifier="EMP-1012",
                        severity="HIGH",
                        error_description="Employee full_name is empty.",
                        field_name="full_name",
                        actual_value="",
                    ),
                    ValidationResult(
                        organization=org,
                        data_source=src_bamboo,
                        employee=bb_employees["BB-1013-DUP"],
                        rule=rules["VAL-002"],
                        employee_identifier="EMP-1013",
                        severity="CRITICAL",
                        error_description="Duplicate employee_number 'EMP-1013' detected within Mock BambooHR.",
                        field_name="employee_number",
                        actual_value="EMP-1013",
                    ),
                ]
            )

        # Seed ReconciliationJob & Results
        if not ReconciliationJob.objects.filter(organization=org).exists():
            job = ReconciliationJob.objects.create(
                organization=org,
                name="Workday vs BambooHR Daily Sync",
                source_a=src_workday,
                source_b=src_bamboo,
                status=ReconciliationJob.Status.COMPLETED,
                total_compared=13,
                matched_count=7,
                mismatch_count=4,
                missing_in_a_count=1,
                missing_in_b_count=1,
                duplicate_count=1,
                started_at=now - timedelta(minutes=15),
                completed_at=now - timedelta(minutes=14),
                triggered_by=user,
            )
            ReconciliationResult.objects.bulk_create(
                [
                    ReconciliationResult(
                        organization=org,
                        job=job,
                        employee_identifier="EMP-1002",
                        mismatch_type="SALARY_MISMATCH",
                        field_name="salary_amount",
                        source_a_value="138000.00",
                        source_b_value="142000.00",
                        severity="HIGH",
                    ),
                    ReconciliationResult(
                        organization=org,
                        job=job,
                        employee_identifier="EMP-1002",
                        mismatch_type="FIELD_MISMATCH",
                        field_name="department",
                        source_a_value="Product",
                        source_b_value="Product Management",
                        severity="LOW",
                    ),
                    ReconciliationResult(
                        organization=org,
                        job=job,
                        employee_identifier="EMP-1005",
                        mismatch_type="STATUS_MISMATCH",
                        field_name="employment_status",
                        source_a_value="ON_LEAVE",
                        source_b_value="ACTIVE",
                        severity="HIGH",
                    ),
                    ReconciliationResult(
                        organization=org,
                        job=job,
                        employee_identifier="EMP-1011",
                        mismatch_type="STATUS_MISMATCH",
                        field_name="employment_status",
                        source_a_value="TERMINATED",
                        source_b_value="ACTIVE",
                        severity="CRITICAL",
                    ),
                    ReconciliationResult(
                        organization=org,
                        job=job,
                        employee_identifier="EMP-1013",
                        mismatch_type="MISSING_IN_SOURCE_A",
                        field_name="employee_number",
                        source_a_value="",
                        source_b_value="EMP-1013",
                        severity="HIGH",
                    ),
                    ReconciliationResult(
                        organization=org,
                        job=job,
                        employee_identifier="EMP-1013",
                        mismatch_type="DUPLICATE_RECORD",
                        field_name="employee_number",
                        source_a_value="",
                        source_b_value="2 records in BambooHR",
                        severity="CRITICAL",
                    ),
                ]
            )

        # Seed IntegrationExecutions
        if not IntegrationExecution.objects.filter(organization=org).exists():
            IntegrationExecution.objects.bulk_create(
                [
                    IntegrationExecution(
                        organization=org,
                        data_source=src_workday,
                        status=IntegrationExecution.Status.PARTIAL,
                        started_at=now - timedelta(minutes=19),
                        completed_at=now - timedelta(minutes=18),
                        duration_ms=842,
                        records_processed=12,
                        records_failed=2,
                        retry_count=0,
                        error_message="2 records flagged with critical validation errors during ingestion.",
                    ),
                    IntegrationExecution(
                        organization=org,
                        data_source=src_bamboo,
                        status=IntegrationExecution.Status.SUCCESS,
                        started_at=now - timedelta(minutes=25),
                        completed_at=now - timedelta(minutes=24),
                        duration_ms=514,
                        records_processed=8,
                        records_failed=0,
                        retry_count=0,
                    ),
                    IntegrationExecution(
                        organization=org,
                        data_source=src_oracle,
                        status=IntegrationExecution.Status.FAILED,
                        started_at=now - timedelta(hours=2),
                        completed_at=now - timedelta(hours=2),
                        duration_ms=45,
                        records_processed=0,
                        records_failed=0,
                        retry_count=1,
                        error_message="Oracle Fusion HCM environment credentials not configured.",
                    ),
                ]
            )

        # Seed Sample AI Investigation
        if not AIInvestigation.objects.filter(organization=org).exists():
            AIInvestigation.objects.create(
                organization=org,
                title="Termination Status Desync for EMP-1011",
                target_type=AIInvestigation.TargetType.RECONCILIATION_RESULT,
                target_id="EMP-1011",
                status=AIInvestigation.Status.COMPLETED,
                model_used="baseline-rule-analyzer",
                prompt_summary="Investigate why EMP-1011 shows TERMINATED in Workday but ACTIVE in BambooHR.",
                confirmed_facts_json=[
                    "In Mock Workday HRIS, EMP-1011 has employment_status='TERMINATED' with effective_date=2024-05-15.",
                    "In Mock BambooHR, EMP-1011 still has employment_status='ACTIVE' as of last sync.",
                ],
                possible_causes_json=[
                    "Termination webhook or scheduled offboarding sync from Workday to BambooHR may have failed or been filtered.",
                    "Effective-dated termination event may not be mapped in the BambooHR connector.",
                ],
                recommended_actions_json=[
                    "Inspect the offboarding integration execution logs around 2024-05-15.",
                    "Verify whether TERMINATED status updates are enabled in the downstream sync pipeline.",
                ],
                technical_report_markdown=(
                    "### Summary\nEMP-1011 exhibits a critical status mismatch between Workday (`TERMINATED`) "
                    "and BambooHR (`ACTIVE`). Immediate review of offboarding sync filters is recommended."
                ),
                requested_by=user,
            )

        # Seed AuditLogs
        if not AuditLog.objects.filter(organization=org).exists():
            AuditLog.objects.bulk_create(
                [
                    AuditLog(
                        organization=org,
                        actor=user,
                        action="RECONCILIATION_COMPLETED",
                        resource_type="ReconciliationJob",
                        resource_id="Workday vs BambooHR",
                        details_json={"mismatches": 4, "matched": 7},
                    ),
                    AuditLog(
                        organization=org,
                        actor=user,
                        action="VALIDATION_SCAN_COMPLETED",
                        resource_type="DataSource",
                        resource_id=str(src_workday.id),
                        details_json={"source": "Mock Workday HRIS", "failures": 7},
                    ),
                    AuditLog(
                        organization=org,
                        actor=user,
                        action="DATA_SOURCE_CREATED",
                        resource_type="DataSource",
                        resource_id=str(src_oracle.id),
                        details_json={
                            "name": "Oracle Fusion HCM (Sandbox)",
                            "status": "UNCONFIGURED",
                        },
                    ),
                ]
            )

        self.stdout.write(self.style.SUCCESS("Demo data seeded successfully for Acme HR Tech."))
