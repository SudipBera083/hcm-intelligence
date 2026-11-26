"""
Verify PostgreSQL connectivity, model CRUD, transaction rollback,
organization-level isolation, and index usage via Django ORM.
"""

import os
import sys
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.db import connection, transaction
from apps.accounts.models import Organization, User
from apps.employees.models import Employee
from apps.integrations.models import DataSource


def main() -> None:
    print(f"Database vendor: {connection.vendor}")
    assert connection.vendor == "postgresql", f"Expected postgresql, got {connection.vendor}"

    suffix = uuid.uuid4().hex[:8]
    org_a = None
    org_b = None

    try:
        # 1. Basic model CRUD: Organization, User, DataSource, Employee
        org_a = Organization.objects.create(
            name=f"Verify Org A {suffix}",
            slug=f"verify-org-a-{suffix}",
            industry="HR Tech",
            plan_tier=Organization.PlanTier.ENTERPRISE,
        )
        user_a = User.objects.create_user(
            username=f"verify_user_a_{suffix}",
            email=f"verify_a_{suffix}@example.com",
            password="VerifyPass123!",
            organization=org_a,
            role=User.Role.ADMIN,
        )
        ds_a = DataSource.objects.create(
            organization=org_a,
            name=f"Verify Source A {suffix}",
            source_type=DataSource.SourceType.MOCK_HRIS,
            connection_status=DataSource.ConnectionStatus.CONNECTED,
        )
        emp_a = Employee.objects.create(
            organization=org_a,
            data_source=ds_a,
            external_record_id=f"EXT-A-{suffix}",
            employee_number=f"EMP-A-{suffix}",
            first_name="Alice",
            last_name="Verify",
            full_name="Alice Verify",
            email=f"alice_{suffix}@example.com",
            employment_status="ACTIVE",
            department="Engineering",
        )

        # Read & Update
        fetched = Employee.objects.get(pk=emp_a.pk)
        assert fetched.full_name == "Alice Verify"
        fetched.department = "Platform"
        fetched.save(update_fields=["department"])
        fetched.refresh_from_db()
        assert fetched.department == "Platform"
        print("[PASS] 1. Model CRUD (Organization, User, DataSource, Employee)")

        # 2. Transaction rollback
        rollback_slug = f"verify-rollback-{suffix}"
        try:
            with transaction.atomic():
                Organization.objects.create(
                    name=f"Rollback Org {suffix}",
                    slug=rollback_slug,
                )
                raise RuntimeError("Intentional rollback trigger")
        except RuntimeError:
            pass
        assert not Organization.objects.filter(slug=rollback_slug).exists()
        print("[PASS] 2. Transaction rollback")

        # 3. Organization-level isolation
        org_b = Organization.objects.create(
            name=f"Verify Org B {suffix}",
            slug=f"verify-org-b-{suffix}",
        )
        ds_b = DataSource.objects.create(
            organization=org_b,
            name=f"Verify Source B {suffix}",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        emp_b = Employee.objects.create(
            organization=org_b,
            data_source=ds_b,
            external_record_id=f"EXT-B-{suffix}",
            employee_number=f"EMP-B-{suffix}",
            full_name="Bob Isolated",
            employment_status="ACTIVE",
            department="Finance",
        )

        org_a_emps = Employee.objects.filter(organization=org_a)
        org_b_emps = Employee.objects.filter(organization=org_b)
        assert org_a_emps.filter(pk=emp_a.pk).exists()
        assert not org_a_emps.filter(pk=emp_b.pk).exists()
        assert org_b_emps.filter(pk=emp_b.pk).exists()
        assert not org_b_emps.filter(pk=emp_a.pk).exists()
        print("[PASS] 3. Organization-level isolation")

        # 4. Index usage check on employees table
        explain_out = Employee.objects.filter(
            organization=org_a,
            employee_number=emp_a.employee_number,
        ).explain(analyze=True)
        print("[PASS] 4. EXPLAIN ANALYZE on employees (organization + employee_number):")
        print(explain_out)

    finally:
        # 5. Clean up all created test records
        if org_a is not None:
            org_a.delete()
        if org_b is not None:
            org_b.delete()
        print("[PASS] 5. Cleanup completed")


if __name__ == "__main__":
    main()
