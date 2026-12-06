from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.employees.services.enterprise_demo_engine import DEMO_ORG_INDUSTRY
from apps.integrations.models import DataSource
from apps.quality.models import AIInvestigation, DataQualitySnapshot, ReconciliationJob


class DashboardSummaryAPITests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(
            name="Northstar Demo Test",
            slug="northstar-demo-test",
            industry=DEMO_ORG_INDUSTRY,
        )
        self.other_org = Organization.objects.create(
            name="Other Isolated Org",
            slug="other-isolated-org",
        )
        self.user = User.objects.create_user(
            username="dash_user",
            email="dash@example.test",
            password="Password123!",
            organization=self.org,
            role=User.Role.ADMIN,
        )
        self.src_a = DataSource.objects.create(
            organization=self.org,
            name="Source A",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            connection_status=DataSource.ConnectionStatus.CONNECTED,
        )
        self.src_b = DataSource.objects.create(
            organization=self.org,
            name="Source B",
            source_type=DataSource.SourceType.MOCK_HRIS,
            connection_status=DataSource.ConnectionStatus.CONNECTED,
        )
        ReconciliationJob.objects.create(
            organization=self.org,
            name="Test Recon",
            source_a=self.src_a,
            source_b=self.src_b,
            status=ReconciliationJob.Status.COMPLETED,
            total_compared=10,
            matched_count=8,
            mismatch_count=2,
        )
        AIInvestigation.objects.create(
            organization=self.org,
            title="Investigate Salary",
            target_id="EMP-1",
            status=AIInvestigation.Status.AI_DISABLED,
            model_used="deterministic-evidence-analyzer",
            investigation_summary="Summary",
            recommended_actions_json=["Check salary mapping"],
        )
        # Isolated other_org investigation should never appear
        AIInvestigation.objects.create(
            organization=self.other_org,
            title="Secret Other Org Investigation",
            target_id="OTHER-1",
            status=AIInvestigation.Status.AI_DISABLED,
        )
        DataQualitySnapshot.objects.create(
            organization=self.org,
            overall_score=93.4,
        )
        self.client.force_authenticate(user=self.user)

    def test_dashboard_summary_exposes_demo_reconciliation_investigations_and_isolation(self):
        res = self.client.get(reverse("dashboard-summary"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        payload = res.data
        self.assertTrue(payload["organization"]["is_synthetic_demo"])
        self.assertEqual(payload["kpis"]["pending_investigations"], 1)
        self.assertEqual(payload["latest_reconciliation"]["total_compared"], 10)
        self.assertEqual(payload["latest_reconciliation"]["matched_count"], 8)
        self.assertEqual(len(payload["recent_investigations"]), 1)
        self.assertEqual(payload["recent_investigations"][0]["title"], "Investigate Salary")
        self.assertEqual(len(payload["quality_history"]), 1)
