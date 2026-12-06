import base64
import re
import zlib
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization
from apps.employees.models import Employee
from apps.integrations.models import (
    BackgroundTaskRun,
    DataSource,
    IntegrationExecution,
)
from apps.quality.models import ValidationRule

User = get_user_model()


@override_settings(CELERY_TASK_ALWAYS_EAGER=True, GEMINI_API_KEY="")
class DemoWorkflowAPITests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(
            name="Northstar Global Enterprises",
            slug="northstar-global",
            industry="SYNTHETIC_ENTERPRISE_DEMO",
            plan_tier=Organization.PlanTier.ENTERPRISE,
        )
        self.other_org = Organization.objects.create(
            name="Other Corp",
            slug="other-corp",
        )
        self.user = User.objects.create_user(
            username="demo_admin",
            email="demo@northstar.test",
            password="Password123!",
            organization=self.org,
            role=User.Role.ADMIN,
        )
        self.no_org_user = User.objects.create_user(
            username="orphan",
            email="orphan@test.local",
            password="Password123!",
            organization=None,
        )
        self.other_user = User.objects.create_user(
            username="other_admin",
            email="other@test.local",
            password="Password123!",
            organization=self.other_org,
            role=User.Role.ADMIN,
        )

    def test_requires_authentication_and_organization(self):
        res = self.client.get("/api/v1/demo/workflow/")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(user=self.no_org_user)
        res = self.client.get("/api/v1/demo/workflow/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_initial_not_started_states(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.get("/api/v1/demo/workflow/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["organization"]["is_synthetic_demo"])
        self.assertFalse(res.data["safety"]["live_oracle_allowed"])
        self.assertFalse(res.data["safety"]["ai_enabled"])
        for stage in (
            "data_sources",
            "synchronization",
            "validation",
            "reconciliation",
            "investigation",
            "reporting",
        ):
            self.assertEqual(res.data["stages"][stage]["status"], "NOT_STARTED")

    def test_end_to_end_workflow_progression_and_tenant_isolation(self):
        source_a = DataSource.objects.create(
            organization=self.org,
            name="Northstar Oracle Fusion HCM",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            config_json={"mock_mode": True, "synthetic_demo": True},
        )
        source_b = DataSource.objects.create(
            organization=self.org,
            name="Northstar Enterprise HRIS",
            source_type=DataSource.SourceType.MOCK_HRIS,
            config_json={"synthetic_demo": True},
        )
        other_source = DataSource.objects.create(
            organization=self.other_org,
            name="Other Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )

        # Seed 1 shared employee with a salary mismatch and 1 missing email
        Employee.objects.create(
            organization=self.org,
            data_source=source_a,
            external_record_id="NS-100",
            employee_number="NS-100",
            first_name="Alex",
            last_name="Rivera",
            full_name="Alex Rivera",
            email="invalid-email",
            employment_status="ACTIVE",
            hire_date=date(2022, 1, 10),
            department="Engineering",
            salary_amount=Decimal("100000.00"),
        )
        Employee.objects.create(
            organization=self.org,
            data_source=source_b,
            external_record_id="NS-100",
            employee_number="NS-100",
            first_name="Alex",
            last_name="Rivera",
            full_name="Alex Rivera",
            email="alex@northstar.test",
            employment_status="ACTIVE",
            hire_date=date(2022, 1, 10),
            department="Engineering",
            salary_amount=Decimal("110000.00"),
        )
        ValidationRule.objects.create(
            organization=self.org,
            rule_code="VAL-004",
            name="Invalid Email Format",
            category=ValidationRule.Category.FORMAT,
            severity=ValidationRule.Severity.MEDIUM,
            target_field="email",
        )

        self.client.force_authenticate(user=self.user)

        # Cross-tenant source sync must be blocked (404)
        cross_sync = self.client.post(f"/api/v1/data-sources/{other_source.id}/sync-async/")
        self.assertEqual(cross_sync.status_code, status.HTTP_404_NOT_FOUND)

        # Sync both synthetic sources without destroying/adding unrelated mock records
        sync_a = self.client.post(f"/api/v1/data-sources/{source_a.id}/sync-async/")
        self.assertEqual(sync_a.status_code, status.HTTP_202_ACCEPTED)
        sync_b = self.client.post(f"/api/v1/data-sources/{source_b.id}/sync-async/")
        self.assertEqual(sync_b.status_code, status.HTTP_202_ACCEPTED)
        self.assertEqual(Employee.objects.filter(organization=self.org).count(), 2)

        # Duplicate active sync task prevented (409)
        BackgroundTaskRun.objects.create(
            organization=self.org,
            task_name="sync_data_source",
            idempotency_key=f"sync:{source_a.id}",
            status=BackgroundTaskRun.Status.RUNNING,
        )
        dup_sync = self.client.post(f"/api/v1/data-sources/{source_a.id}/sync-async/")
        self.assertEqual(dup_sync.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(dup_sync.data["duplicate_prevented"])

        wf_running = self.client.get("/api/v1/demo/workflow/")
        self.assertEqual(wf_running.data["stages"]["synchronization"]["status"], "RUNNING")

        # Complete active task to verify restoration
        BackgroundTaskRun.objects.filter(
            organization=self.org, status=BackgroundTaskRun.Status.RUNNING
        ).update(status=BackgroundTaskRun.Status.COMPLETED)

        # Run validation scan
        val_res = self.client.post("/api/v1/validation-rules/run-scan/", {})
        self.assertEqual(val_res.status_code, status.HTTP_200_OK)
        self.assertEqual(val_res.data["failures_found"], 1)

        # Run reconciliation
        rec_res = self.client.post(
            "/api/v1/reconciliation-jobs/run/",
            {"source_a": str(source_a.id), "source_b": str(source_b.id)},
        )
        self.assertEqual(rec_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(rec_res.data["mismatch_count"], 1)

        # Launch deterministic AI investigation
        inv_res = self.client.post(
            "/api/v1/investigations/",
            {
                "title": "Investigate NS-100 mismatch",
                "target_type": "RECONCILIATION_RESULT",
                "target_id": "NS-100",
                "issue_type": "SALARY_MISMATCH",
                "prompt_summary": "Audit salary discrepancy",
            },
        )
        self.assertEqual(inv_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(inv_res.data["model_used"], "deterministic-evidence-analyzer")

        # Generate Executive PDF report and verify extracted text content
        pdf_res = self.client.get("/api/v1/reports/pdf/executive-quality/")
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        self.assertTrue(pdf_res.content.startswith(b"%PDF"))

        extracted_chunks: list[str] = []
        for match in re.finditer(rb"stream\r?\n(.*?)endstream", pdf_res.content, re.S):
            stream_bytes = match.group(1).strip()
            if stream_bytes.endswith(b"~>"):
                stream_bytes = base64.a85decode(stream_bytes[:-2].strip(), adobe=False)
            try:
                raw = zlib.decompress(stream_bytes).decode("latin1", errors="ignore")
            except zlib.error:
                raw = stream_bytes.decode("latin1", errors="ignore")
            extracted_chunks.extend(re.findall(r"\(([^()]*)\)", raw))
        pdf_text = " ".join(extracted_chunks)
        for expected_fragment in (
            "Northstar Global Enterprises",
            "Executive Data Quality Report",
            "Overall Quality Score",
            "Cross-System Reconciliation Summary",
            "Recent AI Investigations",
            "Synthetic Data Disclaimer",
        ):
            self.assertIn(expected_fragment, pdf_text)
        self.assertNotIn("Password123!", pdf_text)

        # Verify persisted workflow state reflects all stages
        wf = self.client.get("/api/v1/demo/workflow/")
        self.assertEqual(wf.status_code, status.HTTP_200_OK)
        self.assertEqual(wf.data["stages"]["data_sources"]["status"], "COMPLETED")
        self.assertEqual(wf.data["stages"]["synchronization"]["status"], "COMPLETED")
        self.assertEqual(wf.data["stages"]["validation"]["status"], "NEEDS_ATTENTION")
        self.assertEqual(wf.data["stages"]["reconciliation"]["status"], "NEEDS_ATTENTION")
        self.assertEqual(wf.data["stages"]["investigation"]["status"], "COMPLETED")
        self.assertEqual(wf.data["stages"]["reporting"]["status"], "COMPLETED")
        self.assertGreaterEqual(len(wf.data["sample_targets"]), 1)

        # Cross-tenant isolation check
        self.client.force_authenticate(user=self.other_user)
        other_wf = self.client.get("/api/v1/demo/workflow/")
        self.assertEqual(other_wf.status_code, status.HTTP_200_OK)
        self.assertEqual(other_wf.data["summary"]["total_employees"], 0)
        self.assertEqual(other_wf.data["stages"]["reporting"]["status"], "NOT_STARTED")

    def test_failed_execution_shows_failed_stage_and_supports_retry(self):
        source = DataSource.objects.create(
            organization=self.org,
            name="Northstar Oracle Fusion HCM",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            config_json={"mock_mode": True, "synthetic_demo": True},
        )
        execution = IntegrationExecution.objects.create(
            organization=self.org,
            data_source=source,
            status=IntegrationExecution.Status.FAILED,
            error_message="Transient timeout",
        )
        self.client.force_authenticate(user=self.user)
        wf = self.client.get("/api/v1/demo/workflow/")
        self.assertEqual(wf.data["stages"]["synchronization"]["status"], "FAILED")

        retry_res = self.client.post(f"/api/v1/executions/{execution.id}/retry/")
        self.assertEqual(retry_res.status_code, status.HTTP_200_OK)
        self.assertEqual(retry_res.data["status"], "SUCCESS")

        wf_after = self.client.get("/api/v1/demo/workflow/")
        self.assertEqual(wf_after.data["stages"]["synchronization"]["status"], "COMPLETED")
