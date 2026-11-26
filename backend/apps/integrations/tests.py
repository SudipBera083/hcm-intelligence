import os
from unittest.mock import MagicMock, patch

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.employees.models import Assignment, Employee

from .connectors import OracleFusionHCMConnector
from .models import DataSource


class DataSourceTests(APITestCase):
    def setUp(self):
        self.org_a = Organization.objects.create(name="Org A", slug="org-a")
        self.org_b = Organization.objects.create(name="Org B", slug="org-b")
        self.user_a = User.objects.create_user(
            username="user_a", password="Password123!", organization=self.org_a
        )
        self.client.force_authenticate(user=self.user_a)

    def test_organization_isolation_on_data_sources(self):
        DataSource.objects.create(
            organization=self.org_a,
            name="Org A Mock",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        DataSource.objects.create(
            organization=self.org_b,
            name="Org B Secret Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        res = self.client.get(reverse("datasource-list"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["name"], "Org A Mock")

    def test_rejects_sensitive_keys_in_config_json(self):
        res = self.client.post(
            reverse("datasource-list"),
            {
                "name": "Bad Source",
                "source_type": DataSource.SourceType.GENERIC_REST,
                "config_json": {"api_key": "plaintext-secret"},
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_mock_hris_test_connection_succeeds(self):
        ds = DataSource.objects.create(
            organization=self.org_a,
            name="Mock HRIS",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        res = self.client.post(reverse("datasource-test-connection", args=[ds.id]))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["success"])
        self.assertEqual(res.data["connection_status"], DataSource.ConnectionStatus.CONNECTED)

    def test_oracle_without_env_vars_reports_unconfigured(self):
        ds = DataSource.objects.create(
            organization=self.org_a,
            name="Oracle Sandbox",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            credential_env_prefix="UNSET_ORACLE_PREFIX",
        )
        res = self.client.post(reverse("datasource-test-connection", args=[ds.id]))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(res.data["success"])
        self.assertEqual(
            res.data["connection_status"], DataSource.ConnectionStatus.UNCONFIGURED
        )

    def test_oracle_live_auth_blocked_when_allow_live_false(self):
        ds = DataSource.objects.create(
            organization=self.org_a,
            name="Oracle MyLearn",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            credential_env_prefix="MYLEARN_TEST",
        )
        with patch.dict(
            os.environ,
            {
                "MYLEARN_TEST_BASE_URL": "https://oracle.example.test",
                "MYLEARN_TEST_USERNAME": "mylearn_user",
                "MYLEARN_TEST_PASSWORD": "super-secret-password",
                "MYLEARN_TEST_ALLOW_LIVE": "false",
            },
        ):
            res = self.client.post(reverse("datasource-test-connection", args=[ds.id]))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(res.data["success"])
        self.assertEqual(
            res.data["connection_status"], DataSource.ConnectionStatus.UNCONFIGURED
        )
        self.assertNotIn("super-secret-password", str(res.data))

    def test_oracle_mocked_rest_sync_extracts_employees_and_assignments(self):
        ds = DataSource.objects.create(
            organization=self.org_a,
            name="Oracle Mocked REST",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            config_json={"mock_mode": True},
        )
        res = self.client.post(reverse("datasource-sync", args=[ds.id]))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "SUCCESS")
        self.assertEqual(res.data["records_processed"], 2)
        self.assertEqual(res.data["metadata_json"]["pages_fetched"], 2)
        self.assertEqual(Employee.objects.filter(data_source=ds).count(), 2)
        self.assertEqual(Assignment.objects.filter(data_source=ds).count(), 2)

    @patch("apps.integrations.connectors.requests.get")
    def test_oracle_pagination_and_error_handling_with_mocked_http(self, mock_get):
        ds = DataSource.objects.create(
            organization=self.org_a,
            name="Oracle Authorized",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            credential_env_prefix="AUTH_ORACLE",
            config_json={"page_size": 1},
        )
        page1 = MagicMock(ok=True, status_code=200)
        page1.json.return_value = {
            "items": [{"PersonId": "P1", "PersonNumber": "E1", "FirstName": "A", "LastName": "B"}],
            "hasMore": True,
        }
        page2 = MagicMock(ok=True, status_code=200)
        page2.json.return_value = {
            "items": [{"PersonId": "P2", "PersonNumber": "E2", "FirstName": "C", "LastName": "D"}],
            "hasMore": False,
        }
        mock_get.side_effect = [page1, page2]

        with patch.dict(
            os.environ,
            {
                "AUTH_ORACLE_BASE_URL": "https://oracle.example.test",
                "AUTH_ORACLE_USERNAME": "u",
                "AUTH_ORACLE_PASSWORD": "p",
                "AUTH_ORACLE_ALLOW_LIVE": "true",
            },
        ):
            ext = OracleFusionHCMConnector().extract_records(ds)
        self.assertTrue(ext.success)
        self.assertEqual(ext.pages_fetched, 2)
        self.assertEqual(len(ext.employees), 2)

        # Verify 401 handling does not expose credentials
        unauth = MagicMock(ok=False, status_code=401)
        mock_get.side_effect = [unauth]
        with patch.dict(
            os.environ,
            {
                "AUTH_ORACLE_BASE_URL": "https://oracle.example.test",
                "AUTH_ORACLE_USERNAME": "u",
                "AUTH_ORACLE_PASSWORD": "secret-p",
                "AUTH_ORACLE_ALLOW_LIVE": "true",
            },
        ):
            err_ext = OracleFusionHCMConnector().extract_records(ds)
        self.assertFalse(err_ext.success)
        self.assertIn("401", err_ext.error_message)
        self.assertNotIn("secret-p", err_ext.error_message)
