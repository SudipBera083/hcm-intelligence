from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User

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
