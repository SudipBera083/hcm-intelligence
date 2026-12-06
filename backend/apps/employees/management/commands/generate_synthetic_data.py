"""
Reproducible Synthetic Enterprise HR Dataset Generator (Day 8).

Usage:
  python manage.py generate_synthetic_data --employees 10000 --organizations 5 --seed 42
  python manage.py generate_synthetic_data --cleanup

Safety:
  - Only creates synthetic records under organizations with slug prefix "synth-org-"
    and industry "SYNTHETIC_LOAD_TEST".
  - --cleanup strictly deletes only those marked synthetic organizations.
"""

import random
import time
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Organization, User
from apps.employees.models import Assignment, Employee
from apps.integrations.models import DataSource, IntegrationExecution
from apps.quality.models import (
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)

SYNTH_ORG_INDUSTRY = "SYNTHETIC_LOAD_TEST"
SYNTH_SLUG_PREFIX = "synth-org-"

DEPARTMENTS = ("Engineering", "Product", "Finance", "People Ops", "Sales", "Security", "Design")


class Command(BaseCommand):
    help = "Generate or safely clean up deterministic synthetic HR datasets for load testing."

    def add_arguments(self, parser):
        parser.add_argument(
            "--employees", type=int, default=1000, help="Total employees to generate."
        )
        parser.add_argument(
            "--organizations", type=int, default=5, help="Number of synthetic orgs."
        )
        parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility.")
        parser.add_argument(
            "--cleanup",
            action="store_true",
            help="Safely remove only synthetic load-test organizations and their data.",
        )

    def handle(self, *args, **options):
        if options["cleanup"]:
            qs = Organization.objects.filter(
                slug__startswith=SYNTH_SLUG_PREFIX, industry=SYNTH_ORG_INDUSTRY
            )
            count = qs.count()
            qs.delete()
            self.stdout.write(
                self.style.SUCCESS(f"Cleaned up {count} synthetic load-test organization(s).")
            )
            return

        total_employees = max(1, options["employees"])
        num_orgs = max(1, options["organizations"])
        seed = options["seed"]
        rng = random.Random(seed)
        t0 = time.perf_counter()

        now = timezone.now()
        per_org = max(1, total_employees // num_orgs)
        remainder = total_employees - (per_org * num_orgs)

        created_orgs = 0
        created_emps = 0

        for org_idx in range(num_orgs):
            org_emp_target = per_org + (1 if org_idx < remainder else 0)
            slug = f"{SYNTH_SLUG_PREFIX}{seed}-{org_idx + 1}"

            with transaction.atomic():
                org, created = Organization.objects.get_or_create(
                    slug=slug,
                    defaults={
                        "name": f"Synth Enterprise {seed}-{org_idx + 1}",
                        "industry": SYNTH_ORG_INDUSTRY,
                        "plan_tier": Organization.PlanTier.ENTERPRISE,
                    },
                )
                if not created:
                    # Refresh synthetic org cleanly without touching non-synthetic orgs
                    org.employees.all().delete()
                    org.integration_executions.all().delete()
                    org.validation_results.all().delete()
                    org.reconciliation_jobs.all().delete()

                created_orgs += 1
                user, u_created = User.objects.get_or_create(
                    username=f"synth_admin_{seed}_{org_idx + 1}",
                    defaults={
                        "email": f"admin.{seed}.{org_idx + 1}@example.test",
                        "organization": org,
                        "role": User.Role.ADMIN,
                    },
                )
                if u_created:
                    user.set_password("SynthPass123!")
                    user.save()

                src_a, _ = DataSource.objects.get_or_create(
                    organization=org,
                    name="Synth Workday HRIS",
                    defaults={
                        "source_type": DataSource.SourceType.MOCK_HRIS,
                        "connection_status": DataSource.ConnectionStatus.CONNECTED,
                        "last_synced_at": now,
                    },
                )
                src_b, _ = DataSource.objects.get_or_create(
                    organization=org,
                    name="Synth BambooHR",
                    defaults={
                        "source_type": DataSource.SourceType.MOCK_HRIS,
                        "connection_status": DataSource.ConnectionStatus.CONNECTED,
                        "last_synced_at": now,
                    },
                )

                rule_email, _ = ValidationRule.objects.get_or_create(
                    organization=org,
                    rule_code="VAL-004",
                    defaults={
                        "name": "Invalid Email Format",
                        "category": ValidationRule.Category.FORMAT,
                        "severity": ValidationRule.Severity.MEDIUM,
                        "target_field": "email",
                    },
                )
                rule_sal, _ = ValidationRule.objects.get_or_create(
                    organization=org,
                    rule_code="VAL-009",
                    defaults={
                        "name": "Negative Salary",
                        "category": ValidationRule.Category.BUSINESS_RULE,
                        "severity": ValidationRule.Severity.CRITICAL,
                        "target_field": "salary_amount",
                    },
                )

                emp_batch: list[Employee] = []
                for idx in range(org_emp_target):
                    src = src_a if idx % 2 == 0 else src_b
                    is_dup = rng.random() < 0.02 and idx > 0
                    emp_num = f"SYN-{org_idx + 1}-{(idx - 1) if is_dup else idx:06d}"
                    bad_email = rng.random() < 0.08
                    neg_sal = rng.random() < 0.02
                    bad_status = rng.random() < 0.02

                    sal = (
                        Decimal("-1500.00")
                        if neg_sal
                        else Decimal(str(rng.randint(65, 195) * 1000))
                    )
                    dept = DEPARTMENTS[idx % len(DEPARTMENTS)]
                    status_val = "PENDING_UNKNOWN" if bad_status else "ACTIVE"
                    email = (
                        f"invalid_{idx}"
                        if bad_email
                        else f"emp.{seed}.{org_idx}.{idx}@example.test"
                    )

                    emp_batch.append(
                        Employee(
                            organization=org,
                            data_source=src,
                            external_record_id=f"EXT-{org_idx}-{idx}",
                            employee_number=emp_num,
                            first_name=f"Synth{idx}",
                            last_name=f"User{org_idx}",
                            full_name=f"Synth{idx} User{org_idx}",
                            email=email,
                            employment_status=status_val,
                            hire_date=date(2022, 1, 1) + timedelta(days=idx % 700),
                            effective_date=date(2024, 1, 1),
                            department=dept,
                            salary_amount=sal,
                            synced_at=now,
                        )
                    )

                created_list = Employee.objects.bulk_create(emp_batch, batch_size=2000)
                created_emps += len(created_list)

                asg_batch = [
                    Assignment(
                        organization=org,
                        employee=emp,
                        data_source=emp.data_source,
                        external_assignment_id=f"ASG-{emp.external_record_id}",
                        assignment_number=f"A-{emp.employee_number}",
                        assignment_status="ACTIVE",
                        job_title=f"{emp.department} Specialist",
                        department=emp.department,
                        legal_employer="Synth Corp US",
                        effective_start_date=emp.hire_date,
                        is_primary=True,
                    )
                    for emp in created_list
                ]
                Assignment.objects.bulk_create(asg_batch, batch_size=2000)

                val_batch = []
                for emp in created_list:
                    if "@" not in emp.email:
                        val_batch.append(
                            ValidationResult(
                                organization=org,
                                data_source=emp.data_source,
                                employee=emp,
                                rule=rule_email,
                                employee_identifier=emp.employee_number,
                                severity="MEDIUM",
                                error_description="Invalid email format.",
                                field_name="email",
                                actual_value=emp.email,
                            )
                        )
                    if emp.salary_amount is not None and emp.salary_amount < 0:
                        val_batch.append(
                            ValidationResult(
                                organization=org,
                                data_source=emp.data_source,
                                employee=emp,
                                rule=rule_sal,
                                employee_identifier=emp.employee_number,
                                severity="CRITICAL",
                                error_description="Negative salary.",
                                field_name="salary_amount",
                                actual_value=str(emp.salary_amount),
                            )
                        )
                if val_batch:
                    ValidationResult.objects.bulk_create(val_batch, batch_size=2000)

                job = ReconciliationJob.objects.create(
                    organization=org,
                    name=f"Synth Recon {org_idx + 1}",
                    source_a=src_a,
                    source_b=src_b,
                    status=ReconciliationJob.Status.COMPLETED,
                    total_compared=min(100, len(created_list)),
                    matched_count=85,
                    mismatch_count=15,
                    started_at=now,
                    completed_at=now,
                )
                ReconciliationResult.objects.bulk_create(
                    [
                        ReconciliationResult(
                            organization=org,
                            job=job,
                            employee_identifier=created_list[k].employee_number,
                            mismatch_type=ReconciliationResult.MismatchType.SALARY_MISMATCH,
                            field_name="salary_amount",
                            source_a_value="100000",
                            source_b_value="105000",
                            severity="HIGH",
                        )
                        for k in range(min(15, len(created_list)))
                    ]
                )

                IntegrationExecution.objects.bulk_create(
                    [
                        IntegrationExecution(
                            organization=org,
                            data_source=src_a,
                            status=IntegrationExecution.Status.SUCCESS,
                            started_at=now,
                            completed_at=now,
                            duration_ms=250 + org_idx * 25,
                            records_extracted=len(created_list) // 2,
                            records_processed=len(created_list) // 2,
                        ),
                        IntegrationExecution(
                            organization=org,
                            data_source=src_b,
                            status=IntegrationExecution.Status.FAILED,
                            started_at=now,
                            completed_at=now,
                            duration_ms=90,
                            error_message="Simulated synthetic sync failure",
                        ),
                    ]
                )

        elapsed = round(time.perf_counter() - t0, 2)
        self.stdout.write(
            self.style.SUCCESS(
                f"Generated {created_emps} synthetic employees across {created_orgs} org(s) "
                f"(seed={seed}) in {elapsed}s."
            )
        )
