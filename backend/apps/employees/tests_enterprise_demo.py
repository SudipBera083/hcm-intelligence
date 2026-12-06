import json
from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from apps.accounts.models import Organization
from apps.employees.models import Assignment, Employee
from apps.employees.services.enterprise_demo_engine import (
    DEFAULT_ORG_NAME,
    SOURCE_A_NAME,
    SOURCE_B_NAME,
    generate_source_payloads,
)
from apps.integrations.models import DataSource, IntegrationExecution
from apps.quality.models import (
    AIInvestigation,
    ReconciliationResult,
    ValidationResult,
)


class EnterpriseDemoEngineTests(TestCase):
    def test_generator_reproducibility_and_source_independence(self):
        ora_1, hris_1, asg_1, dist_1, man_1 = generate_source_payloads(200, seed=42)
        ora_2, hris_2, asg_2, dist_2, man_2 = generate_source_payloads(200, seed=42)

        self.assertEqual(ora_1, ora_2)
        self.assertEqual(hris_1, hris_2)
        self.assertEqual(asg_1, asg_2)
        self.assertEqual(dist_1, dist_2)
        self.assertEqual(man_1, man_2)
        self.assertEqual(sum(dist_1.values()), 200)
        self.assertEqual(dist_1["clean_match"], 150)
        self.assertEqual(dist_1["salary_mismatch"], 10)
        self.assertEqual(len(man_1), 50)
        self.assertTrue(all(item["PersonId"].startswith("ORA-") for item in ora_1))
        self.assertTrue(all(item["external_record_id"].startswith("HRIS-") for item in hris_1))

    def test_dry_run_and_invalid_employee_count(self):
        out = StringIO()
        call_command(
            "generate_enterprise_demo",
            "--employees=100",
            "--seed=42",
            "--dry-run",
            stdout=out,
        )
        payload = json.loads(out.getvalue())
        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["requested_employees"], 100)
        self.assertFalse(Organization.objects.filter(slug="northstar-global-enterprises").exists())
        self.assertEqual(Employee.objects.count(), 0)

        with self.assertRaises(CommandError):
            call_command("generate_enterprise_demo", "--employees=0")

    def test_full_demo_ingestion_validation_reconciliation_ai_idempotency_and_reset(self):
        unrelated_org = Organization.objects.create(
            name="Unrelated Customer Corp",
            slug="unrelated-customer-corp",
            industry="Healthcare",
        )

        with override_settings(GEMINI_API_KEY=""):
            out = StringIO()
            call_command(
                "generate_enterprise_demo",
                "--employees=200",
                "--seed=42",
                stdout=out,
            )
            summary = json.loads(out.getvalue())

        org = Organization.objects.get(slug="northstar-global-enterprises")
        self.assertEqual(org.name, DEFAULT_ORG_NAME)

        # Two independent sources + IntegrationExecution records
        src_a = DataSource.objects.get(organization=org, name=SOURCE_A_NAME)
        src_b = DataSource.objects.get(organization=org, name=SOURCE_B_NAME)
        self.assertEqual(IntegrationExecution.objects.filter(organization=org).count(), 2)
        self.assertGreater(
            Employee.objects.filter(organization=org, data_source=src_a).count(), 150
        )
        self.assertGreater(
            Employee.objects.filter(organization=org, data_source=src_b).count(), 150
        )
        self.assertGreater(Assignment.objects.filter(organization=org).count(), 300)

        # Validation, Reconciliation, Anomaly Manifest, and AI Investigation findings
        self.assertGreater(ValidationResult.objects.filter(organization=org).count(), 0)
        self.assertIn("VAL-002", summary["validation_by_rule"])
        self.assertIn("VAL-009", summary["validation_by_rule"])
        self.assertGreater(ReconciliationResult.objects.filter(organization=org).count(), 0)
        self.assertIn("SALARY_MISMATCH", summary["reconciliation_summary"]["by_mismatch_type"])
        self.assertIn("STATUS_MISMATCH", summary["reconciliation_summary"]["by_mismatch_type"])
        self.assertGreater(AIInvestigation.objects.filter(organization=org).count(), 0)
        self.assertEqual(Employee.objects.filter(organization=unrelated_org).count(), 0)

        # Reconciliation top-level categories are mutually exclusive and sum to total_compared
        recon = summary["reconciliation_summary"]
        self.assertEqual(
            recon["matched_count"]
            + recon["mismatch_count"]
            + recon["missing_in_a_count"]
            + recon["missing_in_b_count"]
            + recon["duplicate_count"],
            recon["total_compared"],
        )
        # Missing employees are all detected without false name collisions (6 total for N=200)
        self.assertEqual(recon["missing_in_a_count"] + recon["missing_in_b_count"], 6)
        # Anomaly manifest achieves 100% recall on detectable seeded anomalies
        audit = summary["anomaly_audit"]
        self.assertEqual(audit["overall_recall_pct"], 100.0)
        self.assertEqual(audit["total_detected"], audit["total_detectable_anomalies"])

        # Idempotent re-run does not duplicate employees, assignments, or AI investigations
        first_emp_total = Employee.objects.filter(organization=org).count()
        first_asg_total = Assignment.objects.filter(organization=org).count()
        first_val_total = ValidationResult.objects.filter(organization=org).count()
        first_ai_total = AIInvestigation.objects.filter(organization=org).count()
        first_scores = summary["quality_scores"]

        with override_settings(GEMINI_API_KEY=""):
            out2 = StringIO()
            call_command(
                "generate_enterprise_demo",
                "--employees=200",
                "--seed=42",
                stdout=out2,
            )
            summary2 = json.loads(out2.getvalue())

        self.assertEqual(Employee.objects.filter(organization=org).count(), first_emp_total)
        self.assertEqual(Assignment.objects.filter(organization=org).count(), first_asg_total)
        self.assertEqual(ValidationResult.objects.filter(organization=org).count(), first_val_total)
        self.assertEqual(AIInvestigation.objects.filter(organization=org).count(), first_ai_total)
        self.assertEqual(summary2["source_a"]["created"], 0)
        self.assertEqual(summary2["source_b"]["created"], 0)
        self.assertEqual(summary2["quality_scores"], first_scores)

        # Reset requires explicit --confirm-reset and preserves unrelated_org
        with self.assertRaises(CommandError):
            call_command("generate_enterprise_demo", "--reset")

        reset_out = StringIO()
        call_command(
            "generate_enterprise_demo",
            "--reset",
            "--confirm-reset",
            stdout=reset_out,
        )
        self.assertIn("deleted 1 synthetic demo organization(s)", reset_out.getvalue())
        self.assertFalse(Organization.objects.filter(slug="northstar-global-enterprises").exists())
        self.assertTrue(Organization.objects.filter(id=unrelated_org.id).exists())
