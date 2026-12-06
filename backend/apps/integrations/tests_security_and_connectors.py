import os
import socket
from datetime import date
from unittest.mock import MagicMock, patch

import requests
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.integrations.connectors import (
    BaseConnector,
    GenericRESTConnector,
    MockHRISConnector,
    OracleFusionHCMConnector,
    UnsupportedConnectorError,
    get_connector,
)
from apps.integrations.models import DataSource, WebhookDelivery, WebhookEndpoint
from apps.integrations.webhooks import deliver_webhook, validate_webhook_url


class WebhookSecurityAndDeliveryTests(APITestCase):
    def setUp(self):
        self.org_a = Organization.objects.create(name="WH Org A", slug="wh-org-a")
        self.org_b = Organization.objects.create(name="WH Org B", slug="wh-org-b")
        self.admin_a = User.objects.create_user(
            username="wh_admin_a",
            email="wh_a@example.test",
            password="Password123!",
            organization=self.org_a,
            role=User.Role.ADMIN,
        )
        self.endpoint_b = WebhookEndpoint.objects.create(
            organization=self.org_b,
            name="Org B Hook",
            url="https://hooks.orgb.example/events",
            signing_secret="secret-b",
        )

    def test_dns_resolving_to_private_ip_is_rejected(self):
        fake_addrinfo = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 0)),
        ]
        with patch("apps.integrations.webhooks.socket.getaddrinfo", return_value=fake_addrinfo):
            with self.assertRaises(ValueError) as ctx:
                validate_webhook_url("https://internal-alias.example.com/webhook")
        self.assertIn("private, loopback, or reserved", str(ctx.exception))

    def test_deliver_webhook_handles_request_exception_without_leaking_payload(self):
        endpoint = WebhookEndpoint.objects.create(
            organization=self.org_a,
            name="Public Hook",
            url="https://hooks.example.com/events",
            signing_secret="super-secret-key",
        )
        delivery = WebhookDelivery.objects.create(
            organization=self.org_a,
            endpoint=endpoint,
            event_type="sync.completed",
            payload_json={"secret_field": "should_not_appear_in_error"},
        )

        with (
            patch("apps.integrations.webhooks.socket.getaddrinfo", side_effect=socket.gaierror),
            patch(
                "apps.integrations.webhooks.requests.post",
                side_effect=requests.ConnectionError("low-level socket failure"),
            ),
        ):
            updated = deliver_webhook(delivery, max_attempts=2)

        self.assertEqual(updated.status, WebhookDelivery.Status.FAILED)
        self.assertEqual(updated.retry_count, 2)
        self.assertEqual(updated.error_message, "Delivery error: ConnectionError")
        self.assertNotIn("should_not_appear_in_error", updated.error_message)
        self.assertNotIn("super-secret-key", updated.error_message)

    def test_deliver_webhook_blocks_private_ip_before_http_post(self):
        endpoint = WebhookEndpoint.objects.create(
            organization=self.org_a,
            name="Loopback Hook",
            url="http://127.0.0.1:8080/hook",
        )
        delivery = WebhookDelivery.objects.create(
            organization=self.org_a,
            endpoint=endpoint,
            event_type="sync.failed",
            payload_json={},
        )

        with patch("apps.integrations.webhooks.requests.post") as post_mock:
            updated = deliver_webhook(delivery)

        post_mock.assert_not_called()
        self.assertEqual(updated.status, WebhookDelivery.Status.FAILED)
        self.assertIn("SSRF validation blocked delivery", updated.error_message)

    def test_webhook_endpoint_cross_tenant_isolation(self):
        self.client.force_authenticate(user=self.admin_a)
        res = self.client.get(reverse("webhook-detail", args=[self.endpoint_b.id]))
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)


class ConnectorSafetyAndConfigTests(TestCase):
    def test_oracle_connector_blocks_live_mode_when_env_disabled(self):
        org = Organization.objects.create(name="Oracle Safety Org", slug="oracle-safety-org")
        ds = DataSource.objects.create(
            organization=org,
            name="Oracle Live Blocked",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            base_url="https://example-oracle.fa.ocs.oraclecloud.com",
            config_json={"mock_mode": False},
        )
        connector = get_connector(ds.source_type)
        self.assertIsInstance(connector, OracleFusionHCMConnector)

        with patch.dict(os.environ, {"ORACLE_HCM_ALLOW_LIVE": "false"}):
            result = connector.test_connection(ds)
        self.assertFalse(result.success)
        self.assertIn("ORACLE_HCM_ALLOW_LIVE", result.message)

    def test_oracle_connector_live_missing_env_and_http_responses_mocked(self):
        org = Organization.objects.create(name="Oracle Mocked Org", slug="oracle-mocked-org")
        ds = DataSource.objects.create(
            organization=org,
            name="Oracle Mocked",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            credential_env_prefix="ORA_TEST",
            config_json={"mock_mode": False},
        )
        connector = OracleFusionHCMConnector()

        with patch.dict(os.environ, {"ORA_TEST_ALLOW_LIVE": "true"}, clear=False):
            missing = connector.test_connection(ds)
            self.assertFalse(missing.success)
            self.assertEqual(missing.status, DataSource.ConnectionStatus.UNCONFIGURED)

        env = {
            "ORA_TEST_ALLOW_LIVE": "true",
            "ORA_TEST_BASE_URL": "https://oracle.example.test",
            "ORA_TEST_USERNAME": "svc_user",
            "ORA_TEST_PASSWORD": "svc_password",
        }
        with patch.dict(os.environ, env, clear=False):
            ok_resp = MagicMock(ok=True, status_code=200)
            with patch("apps.integrations.connectors.requests.get", return_value=ok_resp):
                res_ok = connector.test_connection(ds)
                self.assertTrue(res_ok.success)
                self.assertEqual(res_ok.status, DataSource.ConnectionStatus.CONNECTED)

            err_resp = MagicMock(ok=False, status_code=401)
            with patch("apps.integrations.connectors.requests.get", return_value=err_resp):
                res_err = connector.test_connection(ds)
                self.assertFalse(res_err.success)
                self.assertEqual(res_err.status, DataSource.ConnectionStatus.ERROR)

            with patch(
                "apps.integrations.connectors.requests.get",
                side_effect=requests.Timeout("timed out"),
            ):
                res_timeout = connector.test_connection(ds)
                self.assertFalse(res_timeout.success)
                self.assertEqual(res_timeout.message, "Oracle connection error: Timeout")

    def test_generic_rest_connector_handles_config_http_statuses_and_network_errors(self):
        org = Organization.objects.create(name="REST Org", slug="rest-connector-org")
        connector = GenericRESTConnector()

        unconfigured_ds = DataSource.objects.create(
            organization=org,
            name="Unconfigured REST",
            source_type=DataSource.SourceType.GENERIC_REST,
            base_url="",
        )
        res_unconf = connector.test_connection(unconfigured_ds)
        self.assertFalse(res_unconf.success)
        self.assertEqual(res_unconf.status, DataSource.ConnectionStatus.UNCONFIGURED)

        ds = DataSource.objects.create(
            organization=org,
            name="Configured REST",
            source_type=DataSource.SourceType.GENERIC_REST,
            base_url="https://api.example.test",
            config_json={"health_endpoint": "/health"},
        )

        with patch(
            "apps.integrations.connectors.requests.get",
            return_value=MagicMock(ok=True, status_code=200),
        ):
            res_ok = connector.test_connection(ds)
            self.assertTrue(res_ok.success)
            self.assertEqual(res_ok.status, DataSource.ConnectionStatus.CONNECTED)

        for code in (400, 401, 403, 404, 429, 503):
            with patch(
                "apps.integrations.connectors.requests.get",
                return_value=MagicMock(ok=False, status_code=code),
            ):
                res_err = connector.test_connection(ds)
                self.assertFalse(res_err.success)
                self.assertEqual(res_err.status, DataSource.ConnectionStatus.ERROR)
                self.assertEqual(res_err.details["status_code"], code)

        with patch(
            "apps.integrations.connectors.requests.get",
            side_effect=requests.ConnectionError("dns failure"),
        ):
            res_net = connector.test_connection(ds)
            self.assertFalse(res_net.success)
            self.assertEqual(res_net.message, "Connection error: ConnectionError")

        # extract_records on GenericRESTConnector uses BaseConnector no-op safely
        extract_noop = connector.extract_records(ds)
        self.assertTrue(extract_noop.success)
        self.assertEqual(extract_noop.mode, "no-op")

    def test_base_connector_and_unsupported_connector_and_mock_date_object(self):
        org = Organization.objects.create(name="Base Conn Org", slug="base-conn-org")
        ds = DataSource.objects.create(
            organization=org,
            name="Mock Date Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
            config_json={
                "mock_employees": [
                    {
                        "external_record_id": "M-1",
                        "employee_number": "EMP-M-1",
                        "first_name": "Ada",
                        "last_name": "Lovelace",
                        "hire_date": date(2024, 1, 15).isoformat(),
                    }
                ]
            },
        )
        base = BaseConnector()
        with self.assertRaises(NotImplementedError):
            base.test_connection(ds)
        self.assertEqual(base.extract_records(ds).mode, "no-op")

        with self.assertRaises(UnsupportedConnectorError):
            get_connector("UNKNOWN_CONNECTOR")

        mock_conn = MockHRISConnector()
        # Inject an actual date object to verify _parse_date date-instance branch
        ds.config_json["mock_employees"][0]["hire_date"] = date(2024, 1, 15)
        res = mock_conn.extract_records(ds)
        self.assertTrue(res.success)
        self.assertEqual(res.employees[0]["hire_date"], date(2024, 1, 15))

    def test_oracle_extract_records_gates_http_errors_json_errors_and_pagination(self):
        org = Organization.objects.create(name="Oracle Extract Org", slug="oracle-extract-org")
        ds = DataSource.objects.create(
            organization=org,
            name="Oracle Live Extract",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            credential_env_prefix="ORA_EXT",
            config_json={"mock_mode": False, "page_size": 1, "max_pages": 2},
        )
        connector = OracleFusionHCMConnector()

        # 1. Live gate disabled -> mode="disabled"
        with patch.dict(os.environ, {"ORA_EXT_ALLOW_LIVE": "false"}, clear=False):
            disabled_res = connector.extract_records(ds)
            self.assertFalse(disabled_res.success)
            self.assertEqual(disabled_res.mode, "disabled")

        # 2. Missing credentials -> mode="unconfigured"
        with patch.dict(
            os.environ,
            {
                "ORA_EXT_ALLOW_LIVE": "true",
                "ORA_EXT_BASE_URL": "",
                "ORA_EXT_USERNAME": "",
                "ORA_EXT_PASSWORD": "",
            },
            clear=False,
        ):
            unconf_res = connector.extract_records(ds)
            self.assertFalse(unconf_res.success)
            self.assertEqual(unconf_res.mode, "unconfigured")

        env = {
            "ORA_EXT_ALLOW_LIVE": "true",
            "ORA_EXT_BASE_URL": "https://oracle.example.test",
            "ORA_EXT_USERNAME": "svc_user",
            "ORA_EXT_PASSWORD": "super-secret-ora-password",
        }
        with patch.dict(os.environ, env, clear=False):
            # 3. Auth failure (401, 403)
            for code in (401, 403):
                with patch(
                    "apps.integrations.connectors.requests.get",
                    return_value=MagicMock(ok=False, status_code=code),
                ):
                    auth_res = connector.extract_records(ds)
                    self.assertFalse(auth_res.success)
                    self.assertIn(f"HTTP {code}", auth_res.error_message)
                    self.assertNotIn("super-secret-ora-password", auth_res.error_message)

            # 4. Other HTTP errors (400, 404, 429, 500, 503)
            for code in (400, 404, 429, 500, 503):
                with patch(
                    "apps.integrations.connectors.requests.get",
                    return_value=MagicMock(ok=False, status_code=code),
                ):
                    err_res = connector.extract_records(ds)
                    self.assertFalse(err_res.success)
                    self.assertEqual(
                        err_res.error_message, f"Oracle REST API returned HTTP {code}."
                    )

            # 5. Timeout and ConnectionError -> sanitized error message
            for exc in (
                requests.Timeout("super-secret-ora-password timeout"),
                requests.ConnectionError("super-secret-ora-password dns"),
            ):
                with patch("apps.integrations.connectors.requests.get", side_effect=exc):
                    net_res = connector.extract_records(ds)
                    self.assertFalse(net_res.success)
                    self.assertIn(exc.__class__.__name__, net_res.error_message)
                    self.assertNotIn("super-secret-ora-password", net_res.error_message)

            # 6. Invalid JSON response (requests.exceptions.JSONDecodeError)
            bad_json_resp = MagicMock(ok=True, status_code=200)
            bad_json_resp.json.side_effect = requests.exceptions.JSONDecodeError("bad json", "", 0)
            with patch("apps.integrations.connectors.requests.get", return_value=bad_json_resp):
                json_res = connector.extract_records(ds)
                self.assertFalse(json_res.success)
                self.assertIn("JSONDecodeError", json_res.error_message)

            # 7. Paginated success + unexpected/incomplete item shapes & invalid date
            page_1 = MagicMock(ok=True, status_code=200)
            page_1.json.return_value = {
                "items": [
                    {"PersonNumber": "SKIP-NO-ID"},
                    {
                        "PersonId": "ORA-9001",
                        "PersonNumber": "EMP-9001",
                        "FirstName": "Grace",
                        "LastName": "Hopper",
                        "HireDate": "not-a-date",
                        "assignments": [
                            {"AssignmentNumber": "SKIP-NO-ASG-ID"},
                            {"AssignmentId": "ASG-9001", "AssignmentNumber": "A-9001"},
                        ],
                    },
                ],
                "hasMore": True,
            }
            page_2 = MagicMock(ok=True, status_code=200)
            page_2.json.return_value = {"items": [], "hasMore": True}

            with patch(
                "apps.integrations.connectors.requests.get",
                side_effect=[page_1, page_2],
            ):
                ok_res = connector.extract_records(ds)
                self.assertTrue(ok_res.success)
                self.assertEqual(ok_res.pages_fetched, 2)
                self.assertEqual(len(ok_res.employees), 1)
                self.assertIsNone(ok_res.employees[0]["hire_date"])
                self.assertEqual(len(ok_res.assignments), 1)
                self.assertEqual(ok_res.assignments[0]["external_assignment_id"], "ASG-9001")
