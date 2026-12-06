import json
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import requests
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.employees.models import Assignment, Employee
from apps.integrations.models import DataSource, IntegrationExecution

from .models import (
    AIInvestigation,
    DataDriftRecord,
    EmployeeMatch,
    IntegrationSLAPolicy,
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
        self.assertTrue(any("VAL-004" in f for f in res.data["confirmed_facts_json"]))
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
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-1",
            employee_number="E-100",
            full_name="Alice One",
            email="alice@example.test",
            hire_date=date(2023, 1, 1),
            effective_date=date(2024, 1, 1),
            department="Eng",
            employment_status="ACTIVE",
            salary_amount=Decimal("100000"),
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_b,
            external_record_id="B-1",
            employee_number="E-100",
            full_name="Alice One",
            email="alice@example.test",
            hire_date=date(2023, 1, 1),
            effective_date=date(2024, 1, 1),
            department="Eng",
            employment_status="ACTIVE",
            salary_amount=Decimal("100000"),
        )
        # Configurable field match (missing employee_number in B, matched by email)
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-2",
            employee_number="E-200",
            full_name="Bob Two",
            email="bob@example.test",
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_b,
            external_record_id="B-2",
            employee_number="",
            full_name="Bob Two",
            email="bob@example.test",
        )
        # Intra-source duplicate in Source B
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_b,
            external_record_id="B-3A",
            employee_number="E-300",
            full_name="Cara Three",
            email="cara@example.test",
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_b,
            external_record_id="B-3B",
            employee_number="E-300",
            full_name="Cara Three",
            email="cara@example.test",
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
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-1",
            employee_number="E-101",
            full_name="Dana",
            email="dana@example.test",
            department="Product",
            employment_status="ACTIVE",
            hire_date=date(2022, 1, 1),
            effective_date=date(2024, 1, 1),
            salary_amount=Decimal("120000.00"),
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_b,
            external_record_id="B-1",
            employee_number="E-101",
            full_name="Dana",
            email="dana@example.test",
            department="Product",
            employment_status="ACTIVE",
            hire_date=date(2022, 1, 1),
            effective_date=date(2024, 6, 1),
            salary_amount=Decimal("130000.00"),
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-2",
            employee_number="E-102",
            full_name="Eli",
            email="eli@example.test",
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
            organization=self.org,
            rule_code="VAL-004",
            name="Email",
            category=ValidationRule.Category.FORMAT,
            severity=ValidationRule.Severity.HIGH,
            target_field="email",
        )
        ValidationRule.objects.create(
            organization=self.org,
            rule_code="VAL-009",
            name="Negative Salary",
            category=ValidationRule.Category.BUSINESS_RULE,
            severity=ValidationRule.Severity.CRITICAL,
            target_field="salary_amount",
        )
        ValidationRule.objects.create(
            organization=self.org,
            rule_code="VAL-010",
            name="Assignment Status",
            category=ValidationRule.Category.BUSINESS_RULE,
            severity=ValidationRule.Severity.MEDIUM,
            target_field="assignment_status",
        )

        emp = Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-9",
            employee_number="E-900",
            full_name="Bad Record",
            email="not-an-email",
            department="Ops",
            employment_status="ACTIVE",
            hire_date=date(2023, 1, 1),
            salary_amount=Decimal("-100.00"),
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp,
            data_source=self.src_a,
            external_assignment_id="ASG-9",
            assignment_number="A-9",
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
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-1",
            employee_number="E-1",
            full_name="Visible Employee",
        )
        other_src = DataSource.objects.create(
            organization=self.other_org,
            name="Other Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        Employee.objects.create(
            organization=self.other_org,
            data_source=other_src,
            external_record_id="O-1",
            employee_number="E-SECRET",
            full_name="Hidden Employee",
        )
        IntegrationExecution.objects.create(
            organization=self.org,
            data_source=self.src_a,
            status=IntegrationExecution.Status.SUCCESS,
            records_processed=1,
        )

        for rtype in ("employees", "validations", "reconciliations", "executions"):
            res = self.client.get(reverse("report-export", args=[rtype]))
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            self.assertIn("text/csv", res["Content-Type"])
            if rtype == "employees":
                body = res.content.decode("utf-8")
                self.assertIn("Visible Employee", body)
                self.assertNotIn("Hidden Employee", body)


class Day3GeminiInvestigationTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="AI Org", slug="ai-org")
        self.user = User.objects.create_user(
            username="ai_user", password="Password123!", organization=self.org
        )
        self.src_a = DataSource.objects.create(
            organization=self.org, name="Workday", source_type=DataSource.SourceType.MOCK_HRIS
        )
        self.src_b = DataSource.objects.create(
            organization=self.org, name="BambooHR", source_type=DataSource.SourceType.MOCK_HRIS
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-1",
            employee_number="E-501",
            full_name="Salary Emp",
            department="Eng",
            employment_status="TERMINATED",
            salary_amount=Decimal("120000"),
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_b,
            external_record_id="B-1",
            employee_number="E-501",
            full_name="Salary Emp",
            department="Eng",
            employment_status="ACTIVE",
            salary_amount=Decimal("135000"),
        )
        run_reconciliation(self.org, self.src_a, self.src_b, actor=self.user)
        self.client.force_authenticate(user=self.user)

    @override_settings(GEMINI_API_KEY="test-fake-key", GEMINI_MODEL="gemini-2.5-flash")
    @patch("apps.quality.ai_service.requests.post")
    def test_gemini_successful_structured_response(self, mock_post):
        payload = {
            "investigation_summary": "E-501 has salary and status mismatches.",
            "issue_type": "SALARY_MISMATCH",
            "severity": "HIGH",
            "confirmed_facts": ["REC:SALARY_MISMATCH:E-501 shows 120000 vs 135000."],
            "possible_causes": ["Compensation sync lag."],
            "evidence_references": ["REC:SALARY_MISMATCH:E-501"],
            "recommended_actions": ["Review compensation sync logs."],
            "confidence": "HIGH",
        }
        mock_resp = MagicMock(ok=True, status_code=200)
        mock_resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]
        }
        mock_post.return_value = mock_resp

        res = self.client.post(
            reverse("aiinvestigation-list"),
            {
                "title": "Salary mismatch for E-501",
                "target_id": "E-501",
                "issue_type": "SALARY_MISMATCH",
                "prompt_summary": "Investigate salary drift",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["status"], AIInvestigation.Status.COMPLETED)
        self.assertEqual(res.data["issue_type"], "SALARY_MISMATCH")
        self.assertEqual(res.data["confidence"], "HIGH")
        self.assertIn("REC:SALARY_MISMATCH:E-501", res.data["evidence_references_json"])

    @override_settings(GEMINI_API_KEY="test-fake-key")
    @patch("apps.quality.ai_service.requests.post")
    def test_gemini_unavailable_falls_back_safely(self, mock_post):
        mock_post.side_effect = requests.ConnectionError("Network unreachable")
        res = self.client.post(
            reverse("aiinvestigation-list"),
            {
                "title": "Status mismatch for E-501",
                "target_id": "E-501",
                "issue_type": "EMPLOYMENT_STATUS_MISMATCH",
                "prompt_summary": "Investigate status drift",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["status"], AIInvestigation.Status.FAILED)
        self.assertEqual(res.data["model_used"], "deterministic-evidence-analyzer")
        self.assertGreater(len(res.data["evidence_references_json"]), 0)

    @override_settings(GEMINI_API_KEY="test-fake-key")
    @patch("apps.quality.ai_service.requests.post")
    def test_gemini_malformed_json_uses_safe_fallback(self, mock_post):
        mock_resp = MagicMock(ok=True, status_code=200)
        mock_resp.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "{not valid json"}]}}]
        }
        mock_post.return_value = mock_resp

        res = self.client.post(
            reverse("aiinvestigation-list"),
            {
                "title": "Malformed response test",
                "target_id": "E-501",
                "prompt_summary": "Verify malformed JSON fallback",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["model_used"], "deterministic-evidence-analyzer")
        self.assertGreater(len(res.data["confirmed_facts_json"]), 0)

    @override_settings(GEMINI_API_KEY="")
    def test_salary_and_status_investigation_evidence_references(self):
        res = self.client.post(
            reverse("aiinvestigation-list"),
            {
                "title": "E-501 employment status investigation",
                "target_id": "E-501",
                "issue_type": "EMPLOYMENT_STATUS_MISMATCH",
                "prompt_summary": "Check status mismatch",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["issue_type"], "EMPLOYMENT_STATUS_MISMATCH")
        self.assertIn("REC:STATUS_MISMATCH:E-501", res.data["evidence_references_json"])
        self.assertIn("REC:SALARY_MISMATCH:E-501", res.data["evidence_references_json"])

    def test_pdf_report_generation_for_all_five_report_types(self):
        for rtype in (
            "executive-quality",
            "reconciliation",
            "validation",
            "integration-health",
            "ai-investigation",
        ):
            res = self.client.get(reverse("report-pdf-export", args=[rtype]))
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            self.assertEqual(res["Content-Type"], "application/pdf")
            self.assertTrue(res.content.startswith(b"%PDF-"))


class Day5ExecutiveAnalyticsTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Analytics Org", slug="analytics-org")
        self.other_org = Organization.objects.create(name="Other Analytics", slug="other-ana")
        self.admin = User.objects.create_user(
            username="ana_admin",
            password="Password123!",
            organization=self.org,
            role=User.Role.ADMIN,
        )
        self.viewer = User.objects.create_user(
            username="ana_viewer",
            password="Password123!",
            organization=self.org,
            role=User.Role.VIEWER,
        )
        self.other_user = User.objects.create_user(
            username="ana_other",
            password="Password123!",
            organization=self.other_org,
            role=User.Role.ADMIN,
        )
        self.src_a = DataSource.objects.create(
            organization=self.org, name="Workday", source_type=DataSource.SourceType.MOCK_HRIS
        )
        self.src_b = DataSource.objects.create(
            organization=self.org, name="BambooHR", source_type=DataSource.SourceType.MOCK_HRIS
        )
        self.client.force_authenticate(user=self.admin)

    def test_empty_dataset_analytics_returns_safe_defaults(self):
        res = self.client.get(reverse("executive-analytics"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["data_quality"]["total_employees"], 0)
        self.assertEqual(res.data["kpis"]["overall_data_quality_score"], 100.0)
        self.assertEqual(res.data["kpis"]["integration_reliability_score"], 100.0)

    def test_drift_tracking_recurring_and_resolved_and_risk_scoring(self):
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A1",
            employee_number="E-700",
            full_name="Drift User",
            email="d@example.test",
            department="Eng",
            employment_status="ACTIVE",
            salary_amount=Decimal("100000"),
            hire_date=date(2023, 1, 1),
            effective_date=date(2024, 1, 1),
        )
        emp_b = Employee.objects.create(
            organization=self.org,
            data_source=self.src_b,
            external_record_id="B1",
            employee_number="E-700",
            full_name="Drift User",
            email="d@example.test",
            department="Eng",
            employment_status="ACTIVE",
            salary_amount=Decimal("110000"),
            hire_date=date(2023, 1, 1),
            effective_date=date(2024, 1, 1),
        )

        # 1st reconciliation -> OPEN drift
        run_reconciliation(self.org, self.src_a, self.src_b, actor=self.admin)
        drift = DataDriftRecord.objects.get(
            organization=self.org, employee_identifier="E-700", affected_field="salary_amount"
        )
        self.assertEqual(drift.status, DataDriftRecord.Status.OPEN)
        self.assertEqual(drift.occurrence_count, 1)

        # 2nd reconciliation -> RECURRING drift
        run_reconciliation(self.org, self.src_a, self.src_b, actor=self.admin)
        drift.refresh_from_db()
        self.assertEqual(drift.status, DataDriftRecord.Status.RECURRING)
        self.assertEqual(drift.occurrence_count, 2)

        # Check risk score & explanation in executive analytics
        res = self.client.get(reverse("executive-analytics"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        risks = res.data["highest_risk_discrepancies"]
        self.assertEqual(len(risks), 1)
        self.assertGreater(risks[0]["risk_score"], 0)
        self.assertIn("Occurrences(x2=10)", risks[0]["score_explanation"])

        # Fix mismatch and re-reconcile -> RESOLVED
        emp_b.salary_amount = Decimal("100000")
        emp_b.save()
        run_reconciliation(self.org, self.src_a, self.src_b, actor=self.admin)
        drift.refresh_from_db()
        self.assertEqual(drift.status, DataDriftRecord.Status.RESOLVED)
        self.assertIsNotNone(drift.resolved_at)

    def test_integration_analytics_sla_violations_and_date_filtering(self):
        IntegrationSLAPolicy.objects.create(
            organization=self.org,
            data_source=self.src_a,
            max_duration_ms=100,
            max_sync_interval_hours=24,
            max_failure_rate_pct=Decimal("10.00"),
        )
        now = timezone.now()
        IntegrationExecution.objects.create(
            organization=self.org,
            data_source=self.src_a,
            status=IntegrationExecution.Status.SUCCESS,
            duration_ms=50,
            records_processed=10,
            completed_at=now,
        )
        IntegrationExecution.objects.create(
            organization=self.org,
            data_source=self.src_a,
            status=IntegrationExecution.Status.FAILED,
            duration_ms=500,
            records_processed=0,
            retry_count=1,
        )

        res = self.client.get(reverse("executive-analytics"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        integ = res.data["integration_analytics"]
        self.assertEqual(integ["total_executions"], 2)
        self.assertEqual(integ["success_percentage"], 50.0)
        sla = res.data["sla_monitoring"]
        self.assertEqual(sla["sla_compliance_percentage"], 0.0)
        self.assertFalse(sla["policies"][0]["is_compliant"])

        # Date-range filtering in the future returns 0 executions
        future = (now + timedelta(days=5)).strftime("%Y-%m-%d")
        res_filtered = self.client.get(reverse("executive-analytics"), {"start_date": future})
        self.assertEqual(res_filtered.data["integration_analytics"]["total_executions"], 0)

    def test_root_cause_grouping_and_large_dataset_and_isolation(self):
        ValidationRule.objects.create(
            organization=self.org,
            rule_code="VAL-004",
            name="Email",
            category=ValidationRule.Category.FORMAT,
            severity=ValidationRule.Severity.HIGH,
            target_field="email",
        )
        emps = [
            Employee(
                organization=self.org,
                data_source=self.src_a,
                external_record_id=f"L-{i}",
                employee_number=f"E-L{i}",
                full_name=f"Synth {i}",
                email="bad-email",
            )
            for i in range(120)
        ]
        Employee.objects.bulk_create(emps)
        run_validation_scan(self.org, actor=self.admin)

        res = self.client.get(reverse("executive-analytics"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["data_quality"]["total_employees"], 120)
        self.assertEqual(res.data["data_quality"]["invalid_employees"], 120)
        self.assertEqual(res.data["root_cause_analytics"]["by_rule"][0]["count"], 120)

        # Organization isolation: other_org sees 0
        self.client.force_authenticate(user=self.other_user)
        other_res = self.client.get(reverse("executive-analytics"))
        self.assertEqual(other_res.data["data_quality"]["total_employees"], 0)

        # RBAC: VIEWER cannot create SLA policy
        self.client.force_authenticate(user=self.viewer)
        rbac_res = self.client.post(
            reverse("slapolicy-list"),
            {"data_source": str(self.src_b.id), "max_duration_ms": 500},
            format="json",
        )
        self.assertEqual(rbac_res.status_code, status.HTTP_403_FORBIDDEN)

    def test_cross_tenant_employee_idor_and_sla_fk_idor_blocked(self):
        other_src = DataSource.objects.create(
            organization=self.other_org,
            name="Other Src",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        other_emp = Employee.objects.create(
            organization=self.other_org,
            data_source=other_src,
            external_record_id="O-99",
            employee_number="E-OTHER-99",
            full_name="Secret Employee",
        )
        # Org A cannot retrieve Org B's employee by UUID
        emp_res = self.client.get(reverse("employee-detail", args=[other_emp.id]))
        self.assertEqual(emp_res.status_code, status.HTTP_404_NOT_FOUND)

        # Org A admin cannot attach Org B's DataSource to an SLA policy
        sla_res = self.client.post(
            reverse("slapolicy-list"),
            {"data_source": str(other_src.id), "max_duration_ms": 500},
            format="json",
        )
        self.assertEqual(sla_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Org A PDF report never leaks Org B's name
        pdf_res = self.client.get(reverse("report-pdf-export", args=["executive-quality"]))
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        self.assertNotIn(b"Other Analytics", pdf_res.content)

    def test_sql_quality_score_consistency_on_mixed_dataset(self):
        # 2 employees x 6 required fields = 12 cells.
        # Emp 1 has all 6 populated (6/6). Emp 2 has 4 populated (missing hire_date, salary_amount) (4/6).
        # Completeness = 10 / 12 = 83.3%
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="S-1",
            employee_number="E-S1",
            full_name="One",
            email="one@example.test",
            department="Eng",
            hire_date=date(2023, 1, 1),
            salary_amount=Decimal("100000"),
        )
        e2 = Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="S-2",
            employee_number="E-S2",
            full_name="Two",
            email="bad",
            department="Eng",
            hire_date=None,
            salary_amount=None,
        )
        rule_fmt = ValidationRule.objects.create(
            organization=self.org,
            rule_code="VAL-004",
            name="Email",
            category=ValidationRule.Category.FORMAT,
            severity=ValidationRule.Severity.MEDIUM,
            target_field="email",
        )
        ValidationResult.objects.create(
            organization=self.org,
            data_source=self.src_a,
            employee=e2,
            rule=rule_fmt,
            employee_identifier="E-S2",
            severity="MEDIUM",
            error_description="Bad email",
        )
        scores = calculate_quality_scores(self.org)
        self.assertEqual(scores["completeness"], 83.3)
        self.assertEqual(scores["validity"], 50.0)
        self.assertEqual(scores["uniqueness"], 100.0)
        self.assertEqual(scores["consistency"], 100.0)
        expected_overall = round(83.3 * 0.25 + 50.0 * 0.30 + 100.0 * 0.20 + 100.0 * 0.25, 1)
        self.assertEqual(scores["overall_score"], expected_overall)
