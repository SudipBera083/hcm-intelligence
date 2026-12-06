from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase

from apps.accounts.models import Organization, User
from apps.employees.models import Assignment, Employee
from apps.integrations.models import AuditLog, DataSource, IntegrationExecution
from apps.quality.models import (
    AIInvestigation,
    ReconciliationJob,
    ValidationResult,
    ValidationRule,
)


class ManagementCommandsTests(TestCase):
    def test_generate_synthetic_data_creates_scoped_orgs_and_cleans_up_safely(self):
        non_synth_org = Organization.objects.create(
            name="Real Enterprise",
            slug="real-enterprise-keep",
            industry="Finance",
        )

        out = StringIO()
        call_command(
            "generate_synthetic_data",
            employees=7,
            organizations=2,
            seed=99,
            stdout=out,
        )

        self.assertIn("Generated 7 synthetic employees across 2 org(s)", out.getvalue())
        synth_orgs = Organization.objects.filter(slug__startswith="synth-org-99-")
        self.assertEqual(synth_orgs.count(), 2)
        self.assertEqual(
            Employee.objects.filter(organization__in=synth_orgs).count(),
            7,
        )
        self.assertEqual(
            Assignment.objects.filter(organization__in=synth_orgs).count(),
            7,
        )
        # Non-synthetic org remains untouched
        self.assertEqual(Employee.objects.filter(organization=non_synth_org).count(), 0)

        # Zero and negative employee/organization counts clamp to 1 without crashing
        call_command(
            "generate_synthetic_data",
            employees=0,
            organizations=0,
            seed=100,
            stdout=StringIO(),
        )
        self.assertEqual(
            Employee.objects.filter(organization__slug="synth-org-100-1").count(),
            1,
        )

        call_command(
            "generate_synthetic_data",
            employees=-5,
            organizations=-2,
            seed=101,
            stdout=StringIO(),
        )
        self.assertEqual(
            Employee.objects.filter(organization__slug="synth-org-101-1").count(),
            1,
        )

        # Repeat execution refreshes existing synthetic orgs without duplicating count
        call_command(
            "generate_synthetic_data",
            employees=7,
            organizations=2,
            seed=99,
            stdout=StringIO(),
        )
        self.assertEqual(
            Employee.objects.filter(organization__in=synth_orgs).count(),
            7,
        )
        self.assertEqual(
            IntegrationExecution.objects.filter(organization__in=synth_orgs).count(),
            4,
        )

        # Cleanup removes only synthetic orgs and preserves non-synthetic org
        cleanup_out = StringIO()
        call_command("generate_synthetic_data", cleanup=True, stdout=cleanup_out)
        self.assertIn("Cleaned up 4 synthetic load-test organization(s).", cleanup_out.getvalue())
        self.assertTrue(Organization.objects.filter(id=non_synth_org.id).exists())

    def test_generate_synthetic_data_generates_validation_failures_at_scale(self):
        call_command(
            "generate_synthetic_data",
            employees=150,
            organizations=1,
            seed=42,
            stdout=StringIO(),
        )
        org = Organization.objects.get(slug="synth-org-42-1")
        self.assertEqual(Employee.objects.filter(organization=org).count(), 150)
        self.assertTrue(ValidationResult.objects.filter(organization=org).exists())
        self.assertTrue(ReconciliationJob.objects.filter(organization=org).exists())

    def test_generate_synthetic_data_rejects_invalid_arguments(self):
        for flag in ("--employees=not-an-int", "--organizations=bad", "--seed=xyz"):
            with self.assertRaises(CommandError):
                call_command("generate_synthetic_data", flag)

    def test_seed_demo_data_requires_debug_or_explicit_flag(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo_data")

    def test_seed_demo_data_creates_demo_workspace_and_is_idempotent(self):
        out = StringIO()
        call_command("seed_demo_data", allow_non_debug=True, stdout=out)
        self.assertIn("Demo data seeded successfully", out.getvalue())

        org = Organization.objects.get(slug="acme-hr-tech")
        self.assertTrue(User.objects.filter(username="demo", organization=org).exists())
        self.assertEqual(DataSource.objects.filter(organization=org).count(), 3)
        self.assertEqual(ValidationRule.objects.filter(organization=org).count(), 10)
        first_emp_count = Employee.objects.filter(organization=org).count()
        self.assertGreater(first_emp_count, 0)
        first_val_count = ValidationResult.objects.filter(organization=org).count()
        self.assertGreater(first_val_count, 0)
        self.assertEqual(ReconciliationJob.objects.filter(organization=org).count(), 1)
        self.assertEqual(IntegrationExecution.objects.filter(organization=org).count(), 3)
        self.assertEqual(AIInvestigation.objects.filter(organization=org).count(), 1)
        self.assertEqual(AuditLog.objects.filter(organization=org).count(), 3)

        # Repeat execution preserves existing org/user/sources/records idempotently
        call_command("seed_demo_data", allow_non_debug=True, stdout=StringIO())
        self.assertEqual(Organization.objects.filter(slug="acme-hr-tech").count(), 1)
        self.assertEqual(User.objects.filter(username="demo").count(), 1)
        self.assertEqual(DataSource.objects.filter(organization=org).count(), 3)
        self.assertEqual(Employee.objects.filter(organization=org).count(), first_emp_count)
        self.assertEqual(ValidationResult.objects.filter(organization=org).count(), first_val_count)
        self.assertEqual(ReconciliationJob.objects.filter(organization=org).count(), 1)
        self.assertEqual(IntegrationExecution.objects.filter(organization=org).count(), 3)
        self.assertEqual(AIInvestigation.objects.filter(organization=org).count(), 1)
        self.assertEqual(AuditLog.objects.filter(organization=org).count(), 3)

    def test_seed_demo_data_preserves_preexisting_org_and_user_and_rejects_bad_args(self):
        pre_org = Organization.objects.create(
            name="Preexisting Acme",
            slug="acme-hr-tech",
            industry="Custom",
        )
        pre_user = User.objects.create_user(
            username="demo",
            email="existing@example.test",
            password="ExistingPassword123!",
            organization=pre_org,
            role=User.Role.VIEWER,
        )

        call_command("seed_demo_data", allow_non_debug=True, stdout=StringIO())

        pre_org.refresh_from_db()
        pre_user.refresh_from_db()
        self.assertEqual(pre_org.name, "Preexisting Acme")
        self.assertEqual(pre_user.email, "existing@example.test")
        self.assertTrue(pre_user.check_password("ExistingPassword123!"))

        with self.assertRaises(CommandError):
            call_command("seed_demo_data", "--invalid-option")
