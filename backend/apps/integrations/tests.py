import os
from unittest.mock import MagicMock, patch

from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.employees.models import Assignment, Employee

from .connectors import OracleFusionHCMConnector
from .models import (
    BackgroundTaskRun,
    DataSource,
    SyncSchedule,
    WebhookDelivery,
    WebhookEndpoint,
)
from .tasks import dispatch_background_task, task_sync_data_source
from .webhooks import (
    compute_hmac_signature,
    dispatch_webhook_event,
    verify_hmac_signature,
)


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
        self.assertEqual(res.data["records_extracted"], 2)
        self.assertEqual(res.data["records_created"], 2)
        self.assertEqual(res.data["records_updated"], 0)
        self.assertEqual(res.data["records_unchanged"], 0)
        self.assertEqual(res.data["metadata_json"]["pages_fetched"], 2)
        self.assertEqual(Employee.objects.filter(data_source=ds).count(), 2)
        # Verify multiple assignments for ORA-3001 + 1 for ORA-3002 = 3 assignments
        self.assertEqual(Assignment.objects.filter(data_source=ds).count(), 3)

        # Repeated synchronization must be idempotent (0 created, 0 updated, 2 unchanged)
        res2 = self.client.post(reverse("datasource-sync", args=[ds.id]))
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data["records_created"], 0)
        self.assertEqual(res2.data["records_updated"], 0)
        self.assertEqual(res2.data["records_unchanged"], 2)
        self.assertEqual(Employee.objects.filter(data_source=ds).count(), 2)

        # Modify one employee locally to simulate upstream drift and re-sync -> 1 updated, 1 unchanged
        emp = Employee.objects.get(data_source=ds, external_record_id="ORA-3001")
        emp.department = "Old Department"
        emp.save()
        res3 = self.client.post(reverse("datasource-sync", args=[ds.id]))
        self.assertEqual(res3.status_code, status.HTTP_200_OK)
        self.assertEqual(res3.data["records_updated"], 1)
        self.assertEqual(res3.data["records_unchanged"], 1)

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

    def test_failed_synchronization_records_execution_error(self):
        ds = DataSource.objects.create(
            organization=self.org_a,
            name="Unconfigured Oracle",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            credential_env_prefix="UNCONFIGURED_SYNC",
        )
        res = self.client.post(reverse("datasource-sync", args=[ds.id]))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "FAILED")
        self.assertEqual(res.data["records_extracted"], 0)
        self.assertIn("ALLOW_LIVE", res.data["error_message"])


class Day4ReliabilityAndObservabilityTests(APITestCase):
    def setUp(self):
        self.org_a = Organization.objects.create(name="Rel Org A", slug="rel-org-a")
        self.org_b = Organization.objects.create(name="Rel Org B", slug="rel-org-b")
        self.user_a = User.objects.create_user(
            username="rel_a",
            password="Password123!",
            organization=self.org_a,
            role=User.Role.ADMIN,
        )
        self.user_b = User.objects.create_user(
            username="rel_b", password="Password123!", organization=self.org_b
        )
        self.ds_a = DataSource.objects.create(
            organization=self.org_a,
            name="Oracle Mock A",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            config_json={"mock_mode": True},
        )
        self.client.force_authenticate(user=self.user_a)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_celery_async_sync_task_execution_and_monitoring(self):
        res = self.client.post(reverse("datasource-sync-async", args=[self.ds_a.id]))
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        self.assertFalse(res.data["duplicate_prevented"])
        self.assertEqual(res.data["task"]["status"], BackgroundTaskRun.Status.COMPLETED)
        self.assertEqual(Employee.objects.filter(data_source=self.ds_a).count(), 2)

        mon = self.client.get(reverse("monitoring-summary"))
        self.assertEqual(mon.status_code, status.HTTP_200_OK)
        self.assertEqual(mon.data["completed_tasks"], 1)

    def test_duplicate_task_and_overlapping_schedule_prevention(self):
        BackgroundTaskRun.objects.create(
            organization=self.org_a,
            task_name="sync_data_source",
            idempotency_key=f"sync:{self.ds_a.id}",
            status=BackgroundTaskRun.Status.RUNNING,
        )
        res = self.client.post(reverse("datasource-sync-async", args=[self.ds_a.id]))
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(res.data["duplicate_prevented"])

        sched = SyncSchedule.objects.create(
            organization=self.org_a,
            data_source=self.ds_a,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=True,
        )
        trig = self.client.post(reverse("syncschedule-trigger", args=[sched.id]))
        self.assertEqual(trig.status_code, status.HTTP_409_CONFLICT)
        self.assertTrue(trig.data["duplicate_prevented"])

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False, CELERY_BROKER_URL="redis://invalid-host:6399/0")
    @patch("apps.integrations.tasks.task_sync_data_source.delay", side_effect=ConnectionError("Redis down"))
    def test_failed_task_when_redis_unavailable_handles_gracefully(self, _mock_delay):
        task_run, created = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="sync:redis-test",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created)
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertIn("Redis", task_run.error_message)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    @patch("apps.integrations.tasks._run_sync_for_source", side_effect=RuntimeError("Transient failure"))
    def test_celery_task_retry_and_max_retries_failure(self, _mock_run):
        task_run, _ = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="sync:retry-test",
            data_source_id=str(self.ds_a.id),
        )
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(task_run.retry_count, 3)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_scheduled_synchronization_execution(self):
        sched = SyncSchedule.objects.create(
            organization=self.org_a,
            data_source=self.ds_a,
            frequency=SyncSchedule.Frequency.DAILY,
            is_enabled=True,
        )
        res = self.client.post(reverse("syncschedule-trigger", args=[sched.id]))
        self.assertEqual(res.status_code, status.HTTP_202_ACCEPTED)
        sched.refresh_from_db()
        self.assertIsNotNone(sched.last_run_at)
        self.assertIsNotNone(sched.next_run_at)

    @patch("apps.integrations.webhooks.requests.post")
    def test_webhook_delivery_hmac_signature_and_retry(self, mock_post):
        WebhookEndpoint.objects.create(
            organization=self.org_a,
            name="SIEM Webhook",
            url="https://hooks.example.test/hcm",
            signing_secret="top-secret-hmac",
            events_json=["SYNC_COMPLETED"],
            is_active=True,
        )

        # Fail twice, succeed on 3rd attempt
        fail_resp = MagicMock(status_code=503)
        ok_resp = MagicMock(status_code=200)
        mock_post.side_effect = [fail_resp, fail_resp, ok_resp]

        deliveries = dispatch_webhook_event(
            self.org_a, "SYNC_COMPLETED", {"data_source": "Oracle Mock A"}
        )
        self.assertEqual(len(deliveries), 1)
        d = deliveries[0]
        self.assertEqual(d.status, WebhookDelivery.Status.DELIVERED)
        self.assertEqual(d.retry_count, 2)
        self.assertTrue(d.signature_header.startswith("sha256="))

        # Verify HMAC verification helper
        sent_body = mock_post.call_args.kwargs["data"]
        self.assertTrue(
            verify_hmac_signature("top-secret-hmac", sent_body, d.signature_header)
        )
        self.assertFalse(
            verify_hmac_signature("wrong-secret", sent_body, d.signature_header)
        )
        # Ensure signing_secret is never exposed in API response
        ep_res = self.client.get(reverse("webhook-list"))
        self.assertNotIn("top-secret-hmac", str(ep_res.data))

    def test_organization_level_task_and_webhook_isolation(self):
        BackgroundTaskRun.objects.create(
            organization=self.org_a,
            task_name="sync_data_source",
            idempotency_key="org-a-task",
            status=BackgroundTaskRun.Status.COMPLETED,
        )
        self.client.force_authenticate(user=self.user_b)
        res = self.client.get(reverse("backgroundtask-list"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 0)

    def test_webhook_ssrf_protection_and_secret_rotation(self):
        # Reject loopback / private IPs
        for bad_url in (
            "http://127.0.0.1:8000/hook",
            "http://localhost/hook",
            "http://169.254.169.254/latest/meta-data",
            "http://10.0.0.5/internal",
        ):
            bad_res = self.client.post(
                reverse("webhook-list"),
                {"name": "Bad Hook", "url": bad_url},
                format="json",
            )
            self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Create valid webhook and rotate secret
        ok_res = self.client.post(
            reverse("webhook-list"),
            {"name": "Valid Hook", "url": "https://hooks.example.test/events"},
            format="json",
        )
        self.assertEqual(ok_res.status_code, status.HTTP_201_CREATED)
        wh_id = ok_res.data["id"]

        rot_res = self.client.post(reverse("webhook-rotate-secret", args=[wh_id]))
        self.assertEqual(rot_res.status_code, status.HTTP_200_OK)
        self.assertTrue(rot_res.data["rotated"])
        self.assertNotIn("signing_secret", rot_res.data)

    def test_cross_tenant_sync_schedule_fk_idor_and_viewer_rbac(self):
        other_ds = DataSource.objects.create(
            organization=self.org_b,
            name="Org B Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        # Org A cannot create SyncSchedule pointing to Org B's DataSource
        res = self.client.post(
            reverse("syncschedule-list"),
            {"data_source": str(other_ds.id), "frequency": "HOURLY", "is_enabled": True},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

        # VIEWER cannot create DataSource or WebhookEndpoint
        viewer = User.objects.create_user(
            username="rel_viewer",
            password="Password123!",
            organization=self.org_a,
            role=User.Role.VIEWER,
        )
        self.client.force_authenticate(user=viewer)
        ds_res = self.client.post(
            reverse("datasource-list"),
            {"name": "Blocked", "source_type": DataSource.SourceType.MOCK_HRIS},
            format="json",
        )
        self.assertEqual(ds_res.status_code, status.HTTP_403_FORBIDDEN)
        wh_res = self.client.post(
            reverse("webhook-list"),
            {"name": "Blocked Hook", "url": "https://hooks.example.test/blocked"},
            format="json",
        )
        self.assertEqual(wh_res.status_code, status.HTTP_403_FORBIDDEN)

    @patch("apps.integrations.webhooks.requests.post")
    def test_webhook_ssrf_ipv6_embedded_creds_and_redirect_blocked(self, mock_post):
        for bad_url in (
            "https://[::1]/hook",
            "https://[fe80::1]/hook",
            "https://[::ffff:127.0.0.1]/hook",
            "https://0.0.0.0/hook",
            "https://user:pass@hooks.example.test/hook",
            "https://metadata.google.internal/computeMetadata/v1/",
        ):
            res = self.client.post(
                reverse("webhook-list"),
                {"name": "Bad SSRF", "url": bad_url},
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, msg=bad_url)

        # Redirect response (302) must be blocked and marked FAILED
        WebhookEndpoint.objects.create(
            organization=self.org_a,
            name="Redirect Hook",
            url="https://hooks.example.test/redir",
            events_json=["SYNC_COMPLETED"],
            is_active=True,
        )
        mock_post.return_value = MagicMock(status_code=302)
        deliveries = dispatch_webhook_event(self.org_a, "SYNC_COMPLETED", {"ok": True})
        self.assertEqual(deliveries[0].status, WebhookDelivery.Status.FAILED)
        self.assertIn("Redirect response", deliveries[0].error_message)
        self.assertFalse(mock_post.call_args.kwargs["allow_redirects"])

    def test_invalid_jwt_token_rejected(self):
        self.client.force_authenticate(user=None)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalid.jwt.token")
        res = self.client.get(reverse("datasource-list"))
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
