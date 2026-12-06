import json
import traceback
import uuid
from datetime import timedelta
from unittest.mock import MagicMock, patch

import redis
import requests
from celery import current_app
from celery.exceptions import MaxRetriesExceededError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.employees.models import Employee
from apps.integrations.connectors import (
    GenericRESTConnector,
    MockHRISConnector,
    OracleFusionHCMConnector,
    UnsupportedConnectorError,
    get_connector,
)
from apps.integrations.models import (
    AuditLog,
    BackgroundTaskRun,
    DataSource,
    IntegrationExecution,
    SyncSchedule,
)
from apps.integrations.tasks import (
    InvalidTaskConfigurationError,
    SanitizedTaskError,
    _execute_tracked_task,
    _sanitize_error_detail,
    classify_task_exception,
    dispatch_background_task,
    recover_stale_running_tasks,
    task_extract_assignments,
    task_extract_employees,
    task_run_scheduled_sync,
    task_sync_data_source,
)


class TaskRetryClassificationTests(TestCase):
    """Day 13.2.5: Permanent vs transient Celery exception classification tests."""

    def setUp(self):
        self.org_a = Organization.objects.create(name="Retry Org A", slug="retry-org-a")
        self.org_b = Organization.objects.create(name="Retry Org B", slug="retry-org-b")
        self.ds_a = DataSource.objects.create(
            organization=self.org_a,
            name="Retry Mock A",
            source_type=DataSource.SourceType.MOCK_HRIS,
            config_json={
                "mock_employees": [
                    {
                        "external_record_id": "RET-1",
                        "employee_number": "EMP-RET-1",
                        "first_name": "Rita",
                        "last_name": "Test",
                        "email": "rita@example.com",
                    }
                ]
            },
        )
        self.ds_b = DataSource.objects.create(
            organization=self.org_b,
            name="Retry Mock B",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )

    def test_exception_classification_matrix(self):
        self.assertEqual(
            classify_task_exception(DataSource.DoesNotExist("missing")),
            (False, "PERMANENT_MISSING_RESOURCE"),
        )
        self.assertEqual(
            classify_task_exception(InvalidTaskConfigurationError("bad config")),
            (False, "PERMANENT_TASK_CONFIGURATION"),
        )
        self.assertEqual(
            classify_task_exception(ValueError("badly formed hexadecimal UUID string")),
            (False, "PERMANENT_INVALID_VALUE"),
        )
        self.assertEqual(
            classify_task_exception(json.JSONDecodeError("bad json", "{", 1)),
            (True, "TRANSIENT_INFRASTRUCTURE"),
        )

        resp_404 = MagicMock(status_code=404)
        self.assertEqual(
            classify_task_exception(requests.HTTPError("404", response=resp_404)),
            (False, "PERMANENT_HTTP_404"),
        )
        resp_503 = MagicMock(status_code=503)
        self.assertEqual(
            classify_task_exception(requests.HTTPError("503", response=resp_503)),
            (True, "TRANSIENT_HTTP_503"),
        )
        self.assertEqual(
            classify_task_exception(TimeoutError("timed out")),
            (True, "TRANSIENT_INFRASTRUCTURE"),
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    def test_missing_datasource_fails_immediately_without_retries(self):
        missing_id = str(uuid.uuid4())
        task_run, created = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="perm:missing-ds",
            data_source_id=missing_id,
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(task_run.retry_count, 0)
        self.assertIn("PERMANENT_MISSING_RESOURCE", task_run.error_message)
        self.assertIn("DoesNotExist", task_run.error_message)
        self.assertTrue(
            AuditLog.objects.filter(
                organization=self.org_a,
                action="BACKGROUND_TASK_PERMANENT_FAILURE",
                resource_id=str(task_run.id),
            ).exists()
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    def test_missing_identifier_and_cross_org_fail_immediately(self):
        run_empty, _ = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="perm:empty-id",
            data_source_id="",
        )
        run_empty.refresh_from_db()
        self.assertEqual(run_empty.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(run_empty.retry_count, 0)
        self.assertIn("PERMANENT_TASK_CONFIGURATION", run_empty.error_message)

        run_cross, _ = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="perm:cross-org",
            data_source_id=str(self.ds_b.id),
        )
        run_cross.refresh_from_db()
        self.assertEqual(run_cross.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(run_cross.retry_count, 0)
        self.assertEqual(Employee.objects.filter(organization=self.org_b).count(), 0)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    @patch(
        "apps.integrations.tasks._run_sync_for_source",
        side_effect=ConnectionError("connect failed to redis://user:supersecret@broker:6379/0"),
    )
    def test_error_message_sanitizes_url_credentials(self, _mock_sync):
        task_run, _ = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="san:creds",
            data_source_id=str(self.ds_a.id),
        )
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(task_run.retry_count, 3)
        self.assertNotIn("supersecret", task_run.error_message)
        self.assertIn("redis://***@broker:6379/0", task_run.error_message)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    def test_transient_failure_retries_and_recovers_to_completed(self):
        attempts = {"count": 0}

        def flaky_then_ok(_org_id, _ds_id):
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise TimeoutError("Temporary upstream timeout")
            return {"status": "SUCCESS", "records_extracted": 1}

        with patch("apps.integrations.tasks._run_sync_for_source", side_effect=flaky_then_ok):
            task_run, _ = dispatch_background_task(
                task_sync_data_source,
                self.org_a,
                task_name="sync_data_source",
                idempotency_key="trans:recover",
                data_source_id=str(self.ds_a.id),
            )

        task_run.refresh_from_db()
        self.assertEqual(attempts["count"], 3)
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertEqual(task_run.retry_count, 2)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    def test_unsupported_connector_and_malformed_uuid_fail_without_retries(self):
        bad_ds = DataSource.objects.create(
            organization=self.org_a,
            name="Unsupported Connector",
            source_type="LEGACY_SOAP_UNSUPPORTED",
        )
        run_bad_conn, _ = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="perm:bad-connector",
            data_source_id=str(bad_ds.id),
        )
        run_bad_conn.refresh_from_db()
        self.assertEqual(run_bad_conn.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(run_bad_conn.retry_count, 0)
        self.assertIn("PERMANENT_TASK_CONFIGURATION", run_bad_conn.error_message)

        run_bad_uuid, _ = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="perm:bad-uuid",
            data_source_id="not-a-valid-uuid",
        )
        run_bad_uuid.refresh_from_db()
        self.assertEqual(run_bad_uuid.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(run_bad_uuid.retry_count, 0)
        self.assertIn("PERMANENT_INVALID_VALUE", run_bad_uuid.error_message)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    @patch(
        "apps.integrations.tasks._run_sync_for_source",
        side_effect=ConnectionError("Temporary network outage"),
    )
    def test_exhausted_transient_retries_mark_task_failed(self, _mock_sync):
        task_run, _ = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="trans:exhaust",
            data_source_id=str(self.ds_a.id),
        )
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(task_run.retry_count, 3)
        self.assertIn("Exhausted 3 retries", task_run.error_message)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_scheduled_sync_still_succeeds_with_classification_enabled(self):
        sched = SyncSchedule.objects.create(
            organization=self.org_a,
            data_source=self.ds_a,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=True,
        )
        task_run, created = dispatch_background_task(
            task_run_scheduled_sync,
            self.org_a,
            task_name="scheduled_sync",
            idempotency_key="sched:reg-ok",
            schedule_id=str(sched.id),
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertEqual(task_run.retry_count, 0)

    def test_sanitize_error_detail_redacts_tokens_query_params_and_urls(self):
        synthetic_cases = [
            (
                "Authorization: Bearer synthetic.bearer.token123 failed on /api",
                "synthetic.bearer.token123",
                "Bearer ***",
            ),
            (
                "GET https://api.example.com/v1?access_token=tok_syn_999&api_key=key_syn_111&apikey=ak_syn_222",
                "tok_syn_999",
                "access_token=***",
            ),
            (
                "Login failed password=syn_pass_123 secret=syn_sec_456 for user",
                "syn_pass_123",
                "password=***",
            ),
            (
                "Broker error redis://default:syn_redis_pw@redis-host:6379/0",
                "syn_redis_pw",
                "redis://***@redis-host:6379/0",
            ),
            (
                "DB error postgresql://hcm_user:syn_pg_pw@db-host:5432/hcm_db",
                "syn_pg_pw",
                "postgresql://***@db-host:5432/hcm_db",
            ),
            (
                "Upstream rejected api_key=TEST_GEMINI_API_KEY_NOT_REAL",
                "TEST_GEMINI_API_KEY_NOT_REAL",
                "api_key=***",
            ),
            (
                "Authorization: syn_raw_header_token_999 rejected on /sync",
                "syn_raw_header_token_999",
                "Authorization: *** rejected on /sync",
            ),
            (
                "HTTPS://syn_user:syn_pw@api.example.com/v1/employees",
                "syn_pw",
                "HTTPS://***@api.example.com/v1/employees",
            ),
            (
                "Upstream key Bearer TEST_OPENAI_API_KEY_NOT_REAL failed",
                "TEST_OPENAI_API_KEY_NOT_REAL",
                "Bearer ***",
            ),
        ]
        for raw_msg, secret_fragment, expected_redacted in synthetic_cases:
            cleaned = _sanitize_error_detail(RuntimeError(raw_msg))
            self.assertNotIn(secret_fragment, cleaned)
            self.assertIn(expected_redacted, cleaned)

        # Ensure normal diagnostic text is not unnecessarily redacted
        diag = _sanitize_error_detail(RuntimeError("Authorization: failed due to upstream 503"))
        self.assertEqual(diag, "Authorization: failed due to upstream 503")

    def test_filesystem_and_redis_exception_classifications(self):
        self.assertEqual(
            classify_task_exception(FileNotFoundError("missing file")),
            (False, "PERMANENT_FILESYSTEM_ERROR"),
        )
        self.assertEqual(
            classify_task_exception(PermissionError("permission denied")),
            (False, "PERMANENT_FILESYSTEM_ERROR"),
        )
        self.assertEqual(
            classify_task_exception(ConnectionResetError("peer reset")),
            (True, "TRANSIENT_INFRASTRUCTURE"),
        )
        self.assertEqual(
            classify_task_exception(redis.exceptions.AuthenticationError("invalid password")),
            (False, "PERMANENT_REDIS_AUTH_ERROR"),
        )
        self.assertEqual(
            classify_task_exception(redis.exceptions.ConnectionError("connection refused")),
            (True, "TRANSIENT_INFRASTRUCTURE"),
        )
        self.assertEqual(
            classify_task_exception(redis.exceptions.TimeoutError("socket timeout")),
            (True, "TRANSIENT_INFRASTRUCTURE"),
        )
        self.assertEqual(
            classify_task_exception(redis.exceptions.BusyLoadingError("Redis is loading")),
            (True, "TRANSIENT_INFRASTRUCTURE"),
        )
        self.assertEqual(
            classify_task_exception(NotADirectoryError("not a directory")),
            (False, "PERMANENT_FILESYSTEM_ERROR"),
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    def test_unsupported_source_type_fails_in_extraction_tasks_without_retries(self):
        bad_ds = DataSource.objects.create(
            organization=self.org_a,
            name="Unsupported Extract Source",
            source_type="UNSUPPORTED_HRIS",
        )
        run_emp, _ = dispatch_background_task(
            task_extract_employees,
            self.org_a,
            task_name="extract_employees",
            idempotency_key="perm:extract-emp-bad",
            data_source_id=str(bad_ds.id),
        )
        run_emp.refresh_from_db()
        self.assertEqual(run_emp.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(run_emp.retry_count, 0)
        self.assertIn("PERMANENT_TASK_CONFIGURATION", run_emp.error_message)

        run_asg, _ = dispatch_background_task(
            task_extract_assignments,
            self.org_a,
            task_name="extract_assignments",
            idempotency_key="perm:extract-asg-bad",
            data_source_id=str(bad_ds.id),
        )
        run_asg.refresh_from_db()
        self.assertEqual(run_asg.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(run_asg.retry_count, 0)
        self.assertIn("PERMANENT_TASK_CONFIGURATION", run_asg.error_message)

    def test_sanitize_json_quoted_spaces_headers_and_prose_preservation(self):
        compact_json = '{"access_token":"syn_compact_123","client_secret":"syn_compact_456"}'
        cleaned_compact = _sanitize_error_detail(RuntimeError(compact_json))
        self.assertEqual(
            cleaned_compact,
            '{"access_token":"***","client_secret":"***"}',
        )

        pretty_json = (
            "{\n"
            '  "access_token": "syn_pretty_123",\n'
            '  "client_secret": "syn_pretty_456",\n'
            '  "refresh_token": "syn_rt_789",\n'
            '  "id_token": "syn_id_101",\n'
            '  "password": "syn pretty secret"\n'
            "}"
        )
        cleaned_pretty = _sanitize_error_detail(RuntimeError(pretty_json))
        for secret_val in (
            "syn_pretty_123",
            "syn_pretty_456",
            "syn_rt_789",
            "syn_id_101",
            "syn pretty secret",
        ):
            self.assertNotIn(secret_val, cleaned_pretty)
        self.assertEqual(json.loads(cleaned_pretty)["access_token"], "***")
        self.assertEqual(json.loads(cleaned_pretty)["password"], "***")

        synthetic_secret_cases = [
            ('password="syn secret with spaces"', "syn secret with spaces", 'password="***"'),
            ("password='syn single quoted spaces'", "syn single quoted spaces", "password='***'"),
            ("X-API-Key: syn-header-api-key-123", "syn-header-api-key-123", "X-API-Key: ***"),
            ("X-Auth-Token: syn-header-auth-999", "syn-header-auth-999", "X-Auth-Token: ***"),
            (
                "api-key=syn_ak_1&client-secret=syn_cs_2&secret-key=syn_sk_3&auth-token=syn_at_4",
                "syn_cs_2",
                "api-key=***&client-secret=***&secret-key=***&auth-token=***",
            ),
            (
                '{"authorization": "syn_json_raw_token_999"}',
                "syn_json_raw_token_999",
                '"authorization": "***"',
            ),
        ]
        for raw_msg, secret_fragment, expected_fragment in synthetic_secret_cases:
            cleaned = _sanitize_error_detail(RuntimeError(raw_msg))
            self.assertNotIn(secret_fragment, cleaned)
            self.assertIn(expected_fragment, cleaned)

        prose_cases = [
            "The access token failed validation",
            "Invalid token: unexpected EOF",
            "User password: expired or must be reset",
            "Basic authentication failed",
            "Missing secret: environment variable not set",
            "Authorization: failed due to upstream 503",
        ]
        for prose in prose_cases:
            self.assertEqual(_sanitize_error_detail(RuntimeError(prose)), prose)

    def test_http_client_error_classification_and_sanitized_wrapper_preservation(self):
        for perm_code in (400, 401, 403, 404, 405, 410, 413, 414, 415, 422):
            resp = MagicMock(status_code=perm_code)
            is_t, label = classify_task_exception(requests.HTTPError(str(perm_code), response=resp))
            self.assertFalse(is_t, msg=f"HTTP {perm_code} must be permanent")
            self.assertEqual(label, f"PERMANENT_HTTP_{perm_code}")

        for trans_code in (408, 409, 429, 500, 502, 503):
            resp = MagicMock(status_code=trans_code)
            is_t, label = classify_task_exception(
                requests.HTTPError(str(trans_code), response=resp)
            )
            self.assertTrue(is_t, msg=f"HTTP {trans_code} must be transient")
            self.assertEqual(label, f"TRANSIENT_HTTP_{trans_code}")

        perm_wrapped = SanitizedTaskError(
            "[PERMANENT_MISSING_RESOURCE] DoesNotExist: DataSource missing",
            original_exception_class="DoesNotExist",
            classification="PERMANENT_MISSING_RESOURCE",
            is_transient=False,
        )
        self.assertEqual(
            classify_task_exception(perm_wrapped), (False, "PERMANENT_MISSING_RESOURCE")
        )

        trans_wrapped = SanitizedTaskError(
            "[TRANSIENT_INFRASTRUCTURE] ConnectionError: redis://***@broker:6379/0",
            original_exception_class="ConnectionError",
            classification="TRANSIENT_INFRASTRUCTURE",
            is_transient=True,
        )
        self.assertEqual(classify_task_exception(trans_wrapped), (True, "TRANSIENT_INFRASTRUCTURE"))

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    def test_celery_result_backend_and_worker_propagation_never_expose_raw_secrets(self):
        raw_secret = "syn_celery_super_secret_98765"
        raw_url_secret = (
            f"https://svc_user:{raw_secret}@api.example.com/v1?access_token={raw_secret}"
        )
        observed_retry_exc = []
        original_retry = task_sync_data_source.retry

        def spy_retry(*args, **kwargs):
            observed_retry_exc.append(kwargs.get("exc"))
            return original_retry(*args, **kwargs)

        task_run = BackgroundTaskRun.objects.create(
            organization=self.org_a,
            task_name="sync_data_source",
            idempotency_key="sec:celery-prop",
            max_retries=1,
        )

        with (
            patch.object(task_sync_data_source, "retry", side_effect=spy_retry),
            patch(
                "apps.integrations.tasks._run_sync_for_source",
                side_effect=ConnectionError(f"Upstream failure calling {raw_url_secret}"),
            ),
        ):
            async_res = task_sync_data_source.apply(
                args=(str(task_run.id), str(self.org_a.id)),
                kwargs={"data_source_id": str(self.ds_a.id)},
            )

        self.assertEqual(len(observed_retry_exc), 1)
        retry_exc = observed_retry_exc[0]
        self.assertIsInstance(retry_exc, SanitizedTaskError)
        self.assertEqual(retry_exc.original_exception_class, "ConnectionError")
        self.assertNotIn(raw_secret, str(retry_exc))
        self.assertIsNone(retry_exc.__cause__)
        self.assertIsNone(retry_exc.__context__)

        # Simulate Celery backend serialization & traceback formatting of raised exception
        with self.assertRaises(SanitizedTaskError) as raised_ctx:
            async_res.get()
        final_exc = raised_ctx.exception
        self.assertNotIn(raw_secret, str(final_exc))
        self.assertIsNone(final_exc.__cause__)
        self.assertIsNone(final_exc.__context__)
        prepared = current_app.backend.prepare_exception(final_exc)
        self.assertNotIn(raw_secret, json.dumps(prepared))
        self.assertIn("ConnectionError", json.dumps(prepared))
        formatted_tb = "".join(
            traceback.format_exception(type(final_exc), final_exc, final_exc.__traceback__)
        )
        self.assertNotIn(raw_secret, formatted_tb)

        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(task_run.retry_count, 1)
        self.assertNotIn(raw_secret, task_run.error_message)

    def test_max_retries_values_0_3_and_5_respected(self):
        for configured_max in (0, 3, 5):
            with self.subTest(max_retries=configured_max):
                with override_settings(
                    CELERY_TASK_ALWAYS_EAGER=True,
                    CELERY_TASK_MAX_RETRIES=configured_max,
                ):
                    with patch(
                        "apps.integrations.tasks._run_sync_for_source",
                        side_effect=TimeoutError(f"Timed out max={configured_max}"),
                    ):
                        task_run, created = dispatch_background_task(
                            task_sync_data_source,
                            self.org_a,
                            task_name="sync_data_source",
                            idempotency_key=f"max-retries:{configured_max}",
                            data_source_id=str(self.ds_a.id),
                        )
                self.assertTrue(created)
                task_run.refresh_from_db()
                self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
                self.assertEqual(task_run.max_retries, configured_max)
                self.assertEqual(task_run.retry_count, configured_max)
                self.assertIn(f"Exhausted {configured_max} retries", task_run.error_message)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    def test_max_retries_exceeded_error_transitions_to_failed_not_retrying(self):
        task_run = BackgroundTaskRun.objects.create(
            organization=self.org_a,
            task_name="sync_data_source",
            idempotency_key="max-exceeded:1",
            max_retries=3,
        )
        with (
            patch.object(
                task_sync_data_source,
                "retry",
                side_effect=MaxRetriesExceededError("limit reached"),
            ),
            patch(
                "apps.integrations.tasks._run_sync_for_source",
                side_effect=ConnectionError("Connection lost password=syn_leak_guard"),
            ),
        ):
            async_res = task_sync_data_source.apply(
                args=(str(task_run.id), str(self.org_a.id)),
                kwargs={"data_source_id": str(self.ds_a.id)},
            )

        self.assertTrue(async_res.failed())
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(task_run.retry_count, 0)
        self.assertIn("Exhausted 3 retries", task_run.error_message)
        self.assertNotIn("syn_leak_guard", task_run.error_message)

    def test_stale_recovery_cannot_be_overwritten_by_late_worker_completion_or_failure(self):
        for late_mode in ("complete", "fail"):
            with self.subTest(late_mode=late_mode):
                task_run = BackgroundTaskRun.objects.create(
                    organization=self.org_a,
                    task_name="sync_data_source",
                    idempotency_key=f"stale-race:{late_mode}",
                    status=BackgroundTaskRun.Status.PENDING,
                )
                task_run.started_at = timezone.now() - timedelta(hours=2)
                task_run.save(update_fields=["started_at", "updated_at"])

                mock_self = MagicMock()
                mock_self.request.id = f"celery-{late_mode}"
                mock_self.request.retries = 0

                def _slow_fn(run_id=task_run.id, mode=late_mode):
                    # Backdate started_at so stale recovery marks row FAILED mid-execution
                    BackgroundTaskRun.objects.filter(id=run_id).update(
                        started_at=timezone.now() - timedelta(hours=2)
                    )
                    recovered = recover_stale_running_tasks(
                        organization=self.org_a, stale_after_seconds=1800
                    )
                    self.assertEqual(len(recovered), 1)
                    if mode == "fail":
                        raise TimeoutError("Late worker timeout")
                    return {"status": "SUCCESS", "records_extracted": 99}

                _execute_tracked_task(mock_self, str(task_run.id), _slow_fn)

                task_run.refresh_from_db()
                self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
                self.assertIsNotNone(task_run.recovered_at)
                self.assertIn("Recovered stale RUNNING task", task_run.recovery_reason)
                self.assertIn("Recovered stale RUNNING task", task_run.error_message)
                self.assertEqual(task_run.result_json, {})

    def test_existing_completed_task_is_protected_from_late_execution_or_failure(self):
        original_result = {"status": "SUCCESS", "records_extracted": 7}
        task_run = BackgroundTaskRun.objects.create(
            organization=self.org_a,
            task_name="sync_data_source",
            idempotency_key="terminal:completed-guard",
            status=BackgroundTaskRun.Status.COMPLETED,
            completed_at=timezone.now(),
            duration_ms=42,
            result_json=original_result,
        )
        mock_self = MagicMock()
        mock_self.request.id = "late-redelivery"
        mock_self.request.retries = 0
        fn = MagicMock(side_effect=RuntimeError("Should never execute"))

        returned = _execute_tracked_task(mock_self, str(task_run.id), fn)
        fn.assert_not_called()
        self.assertEqual(returned, original_result)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertEqual(task_run.result_json, original_result)
        self.assertEqual(task_run.error_message, "")

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    def test_extraction_tasks_enforce_tenant_isolation_and_supported_connectors(self):
        self.assertIsInstance(get_connector(DataSource.SourceType.MOCK_HRIS), MockHRISConnector)
        self.assertIsInstance(
            get_connector(DataSource.SourceType.GENERIC_REST), GenericRESTConnector
        )
        self.assertIsInstance(
            get_connector(DataSource.SourceType.ORACLE_FUSION_HCM), OracleFusionHCMConnector
        )
        with self.assertRaises(UnsupportedConnectorError):
            get_connector("UNKNOWN_HRIS")

        run_emp_cross, _ = dispatch_background_task(
            task_extract_employees,
            self.org_a,
            task_name="extract_employees",
            idempotency_key="iso:extract-emp-cross",
            data_source_id=str(self.ds_b.id),
        )
        run_emp_cross.refresh_from_db()
        self.assertEqual(run_emp_cross.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(run_emp_cross.retry_count, 0)
        self.assertIn("PERMANENT_MISSING_RESOURCE", run_emp_cross.error_message)

        run_asg_cross, _ = dispatch_background_task(
            task_extract_assignments,
            self.org_a,
            task_name="extract_assignments",
            idempotency_key="iso:extract-asg-cross",
            data_source_id=str(self.ds_b.id),
        )
        run_asg_cross.refresh_from_db()
        self.assertEqual(run_asg_cross.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(run_asg_cross.retry_count, 0)
        self.assertIn("PERMANENT_MISSING_RESOURCE", run_asg_cross.error_message)


class RetryMonitoringAPITests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Mon Retry Org", slug="mon-retry-org")
        self.org_other = Organization.objects.create(name="Mon Other Org", slug="mon-other-org")
        self.user = User.objects.create_user(
            username="mon_retry_user",
            password="Password123!",
            organization=self.org,
            role=User.Role.ADMIN,
        )
        self.client.force_authenticate(user=self.user)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=3)
    def test_monitoring_counts_permanent_failure_with_zero_retries(self):
        dispatch_background_task(
            task_sync_data_source,
            self.org,
            task_name="sync_data_source",
            idempotency_key="mon:perm-fail",
            data_source_id=str(uuid.uuid4()),
        )
        res = self.client.get(reverse("monitoring-summary"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["failed_tasks"], 1)
        self.assertEqual(res.data["total_retries"], 0)

    def test_api_actions_reject_unsupported_connector_and_preserve_tenant_isolation(self):
        bad_ds = DataSource.objects.create(
            organization=self.org,
            name="Unsupported API Source",
            source_type="LEGACY_UNSUPPORTED",
        )
        bad_exec = IntegrationExecution.objects.create(
            organization=self.org,
            data_source=bad_ds,
            status=IntegrationExecution.Status.FAILED,
        )

        res_test = self.client.post(reverse("datasource-test-connection", args=[bad_ds.id]))
        self.assertEqual(res_test.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Unsupported connector", res_test.data["detail"])

        res_sync = self.client.post(reverse("datasource-sync", args=[bad_ds.id]))
        self.assertEqual(res_sync.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Unsupported connector", res_sync.data["detail"])

        res_retry = self.client.post(reverse("execution-retry", args=[bad_exec.id]))
        self.assertEqual(res_retry.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Unsupported connector", res_retry.data["detail"])

        # Cross-tenant DataSource access remains blocked (404 via OrganizationScopedMixin)
        other_ds = DataSource.objects.create(
            organization=self.org_other,
            name="Other Org Mock",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        res_cross = self.client.post(reverse("datasource-sync", args=[other_ds.id]))
        self.assertEqual(res_cross.status_code, status.HTTP_404_NOT_FOUND)
