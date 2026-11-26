from datetime import date
from decimal import Decimal

from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.employees.models import Assignment, Employee
from apps.integrations.models import DataSource, IntegrationExecution

from .models import (
    AIInvestigation,
    EmployeeMatch,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)
from .services.identity_resolution import resolve_identities
from .services.reconciliation_engine import run_reconciliation
from .services.scoring_engine import calculate_quality_scores
from .services.validation_engine import run_validation_scan


class QualityAndDashboardTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Quality Org", slug="quality-org")
        self.user = User.objects.create_user(
            username="q_user", password="Password123!", organization=self.org
        )
        self.source = DataSource.objects.create(
            organization=self.org,
            name="Mock HRIS",
            source_type=DataSource.SourceType.MOCK_HRIS,
            connection_status=DataSource.ConnectionStatus.CONNECTED,
        )
        self.emp = Employee.objects.create(
            organization=self.org,
            data_source=self.source,
            external_record_id="EXT-10",
            employee_number="EMP-10",
            full_name="Test Employee",
        )
        self.rule = ValidationRule.objects.create(
            organization=self.org,
            rule_code="VAL-004",
            name="Email Format",
            category=ValidationRule.Category.FORMAT,
            severity=ValidationRule.Severity.CRITICAL,
            target_field="email",
        )
        ValidationResult.objects.create(
            organization=self.org,
            data_source=self.source,
            employee=self.emp,
            rule=self.rule,
            employee_identifier="EMP-10",
            severity="CRITICAL",
            error_description="Missing email",
            field_name="email",
        )
        self.client.force_authenticate(user=self.user)

    def test_dashboard_summary_metrics_and_quality_breakdown(self):
        res = self.client.get(reverse("dashboard-summary"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        kpis = res.data["kpis"]
        self.assertEqual(kpis["total_employees"], 1)
        self.assertEqual(kpis["connected_sources"], 1)
        self.assertEqual(kpis["validation_failures"], 1)
        self.assertIn("quality_breakdown", res.data)
        self.assertEqual(res.data["quality_breakdown"]["validity"], 0.0)

    @override_settings(GEMINI_API_KEY="")
    def test_ai_investigation_uses_deterministic_fallback_with_real_evidence(self):
        res = self.client.post(
            reverse("aiinvestigation-list"),
            {
                "title": "Investigate EMP-10 missing email",
                "target_type": AIInvestigation.TargetType.VALIDATION_RESULT,
                "target_id": "EMP-10",
                "prompt_summary": "Check why email is missing",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["status"], AIInvestigation.Status.AI_DISABLED)
        self.assertTrue(
            any("VAL-004" in f for f in res.data["confirmed_facts_json"])
        )
        self.assertGreater(len(res.data["possible_causes_json"]), 0)


class Phase2IntelligenceEngineTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Intel Org", slug="intel-org")
        self.other_org = Organization.objects.create(name="Other Org", slug="other-org")
        self.user = User.objects.create_user(
            username="intel_user", password="Password123!", organization=self.org
        )
        self.src_a = DataSource.objects.create(
            organization=self.org,
            name="Workday",
            source_type=DataSource.SourceType.MOCK_HRIS,
            connection_status=DataSource.ConnectionStatus.CONNECTED,
        )
        self.src_b = DataSource.objects.create(
            organization=self.org,
            name="BambooHR",
            source_type=DataSource.SourceType.MOCK_HRIS,
            connection_status=DataSource.ConnectionStatus.CONNECTED,
        )
        self.client.force_authenticate(user=self.user)

    def test_identity_resolution_exact_field_duplicate_and_missing(self):
        # Exact match across systems (NOT a duplicate!)
        Employee.objects.create(
            organization=self.org, data_source=self.src_a, external_record_id="A-1",
            employee_number="E-100", full_name="Alice One", email="alice@example.test",
            hire_date=date(2023, 1, 1), effective_date=date(2024, 1, 1),
            department="Eng", employment_status="ACTIVE", salary_amount=Decimal("100000"),
        )
        Employee.objects.create(
            organization=self.org, data_source=self.src_b, external_record_id="B-1",
            employee_number="E-100", full_name="Alice One", email="alice@example.test",
            hire_date=date(2023, 1, 1), effective_date=date(2024, 1, 1),
            department="Eng", employment_status="ACTIVE", salary_amount=Decimal("100000"),
        )
        # Configurable field match (missing employee_number in B, matched by email)
        Employee.objects.create(
            organization=self.org, data_source=self.src_a, external_record_id="A-2",
            employee_number="E-200", full_name="Bob Two", email="bob@example.test",
        )
        Employee.objects.create(
            organization=self.org, data_source=self.src_b, external_record_id="B-2",
            employee_number="", full_name="Bob Two", email="bob@example.test",
        )
        # Intra-source duplicate in Source B
        Employee.objects.create(
            organization=self.org, data_source=self.src_b, external_record_id="B-3A",
            employee_number="E-300", full_name="Cara Three", email="cara@example.test",
        )
        Employee.objects.create(
            organization=self.org, data_source=self.src_b, external_record_id="B-3B",
            employee_number="E-300", full_name="Cara Three", email="cara@example.test",
        )

        summary = resolve_identities(self.org, self.src_a, self.src_b)
        self.assertEqual(summary["exact_matches"], 1)
        self.assertEqual(summary["field_matches"], 1)
        self.assertEqual(summary["potential_duplicates"], 1)
        self.assertEqual(summary["missing_in_a"], 1)  # E-300 is only in B

        # Cross-system E-100 is AUTO_MATCHED, not POTENTIAL_DUPLICATE
        e100 = EmployeeMatch.objects.get(organization=self.org, employee_identifier="E-100")
        self.assertEqual(e100.match_type, EmployeeMatch.MatchType.EXACT_ID)
        self.assertEqual(e100.confidence_score, Decimal("100.00"))

    def test_reconciliation_salary_effective_date_and_missing_detection(self):
        Employee.objects.create(
            organization=self.org, data_source=self.src_a, external_record_id="A-1",
            employee_number="E-101", full_name="Dana", email="dana@example.test",
            department="Product", employment_status="ACTIVE",
            hire_date=date(2022, 1, 1), effective_date=date(2024, 1, 1),
            salary_amount=Decimal("120000.00"),
        )
        Employee.objects.create(
            organization=self.org, data_source=self.src_b, external_record_id="B-1",
            employee_number="E-101", full_name="Dana", email="dana@example.test",
            department="Product", employment_status="ACTIVE",
            hire_date=date(2022, 1, 1), effective_date=date(2024, 6, 1),
            salary_amount=Decimal("130000.00"),
        )
        Employee.objects.create(
            organization=self.org, data_source=self.src_a, external_record_id="A-2",
            employee_number="E-102", full_name="Eli", email="eli@example.test",
        )

        job = run_reconciliation(self.org, self.src_a, self.src_b, actor=self.user)
        self.assertEqual(job.missing_in_b_count, 1)
        self.assertEqual(job.mismatch_count, 1)

        types = set(
            ReconciliationResult.objects.filter(job=job).values_list("mismatch_type", flat=True)
        )
        self.assertIn(ReconciliationResult.MismatchType.SALARY_MISMATCH, types)
        self.assertIn(ReconciliationResult.MismatchType.DATE_MISMATCH, types)
        self.assertIn(ReconciliationResult.MismatchType.MISSING_IN_SOURCE_B, types)

    def test_validation_engine_and_scoring_engine(self):
        ValidationRule.objects.create(
            organization=self.org, rule_code="VAL-004", name="Email",
            category=ValidationRule.Category.FORMAT, severity=ValidationRule.Severity.HIGH,
            target_field="email",
        )
        ValidationRule.objects.create(
            organization=self.org, rule_code="VAL-009", name="Negative Salary",
            category=ValidationRule.Category.BUSINESS_RULE, severity=ValidationRule.Severity.CRITICAL,
            target_field="salary_amount",
        )
        ValidationRule.objects.create(
            organization=self.org, rule_code="VAL-010", name="Assignment Status",
            category=ValidationRule.Category.BUSINESS_RULE, severity=ValidationRule.Severity.MEDIUM,
            target_field="assignment_status",
        )

        emp = Employee.objects.create(
            organization=self.org, data_source=self.src_a, external_record_id="A-9",
            employee_number="E-900", full_name="Bad Record", email="not-an-email",
            department="Ops", employment_status="ACTIVE",
            hire_date=date(2023, 1, 1), salary_amount=Decimal("-100.00"),
        )
        Assignment.objects.create(
            organization=self.org, employee=emp, data_source=self.src_a,
            external_assignment_id="ASG-9", assignment_number="A-9",
            assignment_status="INVALID_ASG_STATUS",
        )

        summary = run_validation_scan(self.org, actor=self.user)
        self.assertEqual(summary["records_scanned"], 1)
        self.assertEqual(summary["failures_found"], 3)

        scores = calculate_quality_scores(self.org)
        self.assertEqual(scores["completeness"], 100.0)
        self.assertEqual(scores["validity"], 0.0)
        self.assertEqual(scores["uniqueness"], 100.0)

    def test_csv_exports_and_organization_isolation(self):
        Employee.objects.create(
            organization=self.org, data_source=self.src_a, external_record_id="A-1",
            employee_number="E-1", full_name="Visible Employee",
        )
        other_src = DataSource.objects.create(
            organization=self.other_org, name="Other Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        Employee.objects.create(
            organization=self.other_org, data_source=other_src, external_record_id="O-1",
            employee_number="E-SECRET", full_name="Hidden Employee",
        )
        IntegrationExecution.objects.create(
            organization=self.org, data_source=self.src_a,
            status=IntegrationExecution.Status.SUCCESS, records_processed=1,
        )

        for rtype in ("employees", "validations", "reconciliations", "executions"):
            res = self.client.get(reverse("report-export", args=[rtype]))
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            self.assertIn("text/csv", res["Content-Type"])
            if rtype == "employees":
                body = res.content.decode("utf-8")
                self.assertIn("Visible Employee", body)
                self.assertNotIn("Hidden Employee", body)
