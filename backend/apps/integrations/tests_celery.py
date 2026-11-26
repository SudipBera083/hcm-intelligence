from unittest.mock import patch

import redis
from django.test import TestCase, override_settings

from apps.accounts.models import Organization, User
from apps.employees.models import Assignment, Employee
from apps.integrations.models import BackgroundTaskRun, DataSource
from apps.integrations.tasks import (
    dispatch_background_task,
    task_extract_assignments,
    task_extract_employees,
    task_sync_data_source,
)
from apps.quality.models import AIInvestigation, ReconciliationJob, ValidationRule
from apps.quality.tasks import (
    task_generate_pdf_report,
    task_run_ai_investigation,
    task_run_reconciliation,
    task_run_validation_scan,
)


class CeleryTaskVerificationTests(TestCase):
    """Comprehensive verification suite for Celery tasks, state machine, idempotency, and org isolation."""

    def setUp(self):
        self.org_a = Organization.objects.create(name="Celery Org A", slug="celery-org-a")
        self.org_b = Organization.objects.create(name="Celery Org B", slug="celery-org-b")
        self.user_a = User.objects.create_user(
            username="celery_user_a",
            password="Password123!",
            organization=self.org_a,
            role=User.Role.ADMIN,
        )
        self.ds_a = DataSource.objects.create(
            organization=self.org_a,
            name="Oracle Mock A",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            config_json={"mock_mode": True},
        )
        self.ds_a2 = DataSource.objects.create(
            organization=self.org_a,
            name="Mock HRIS A2",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_b = DataSource.objects.create(
            organization=self.org_b,
            name="Oracle Mock B",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            config_json={"mock_mode": True},
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_state_machine_pending_running_completed(self):
        observed_statuses = []
        original_save = BackgroundTaskRun.save

        def tracking_save(instance, *args, **kwargs):
            observed_statuses.append(instance.status)
            return original_save(instance, *args, **kwargs)

        with patch.object(BackgroundTaskRun, "save", autospec=True, side_effect=tracking_save):
            task_run, created = dispatch_background_task(
                task_sync_data_source,
                self.org_a,
                task_name="sync_data_source",
                idempotency_key="state:completed",
                triggered_by=self.user_a,
                data_source_id=str(self.ds_a.id),
            )

        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertIsNotNone(task_run.started_at)
        self.assertIsNotNone(task_run.completed_at)
        self.assertGreaterEqual(task_run.duration_ms, 1)
        self.assertIn(BackgroundTaskRun.Status.RUNNING, observed_statuses)
        self.assertIn(BackgroundTaskRun.Status.COMPLETED, observed_statuses)
        self.assertLess(
            observed_statuses.index(BackgroundTaskRun.Status.RUNNING),
            observed_statuses.index(BackgroundTaskRun.Status.COMPLETED),
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=0)
    @patch("apps.integrations.tasks._run_sync_for_source", side_effect=RuntimeError("Boom"))
    def test_state_machine_pending_running_failed(self, _mock_sync):
        observed_statuses = []
        original_save = BackgroundTaskRun.save

        def tracking_save(instance, *args, **kwargs):
            observed_statuses.append(instance.status)
            return original_save(instance, *args, **kwargs)

        with patch.object(BackgroundTaskRun, "save", autospec=True, side_effect=tracking_save):
            task_run, created = dispatch_background_task(
                task_sync_data_source,
                self.org_a,
                task_name="sync_data_source",
                idempotency_key="state:failed",
                data_source_id=str(self.ds_a.id),
            )

        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertIsNotNone(task_run.started_at)
        self.assertIsNotNone(task_run.completed_at)
        self.assertIn("Boom", task_run.error_message)
        self.assertIn(BackgroundTaskRun.Status.RUNNING, observed_statuses)
        self.assertIn(BackgroundTaskRun.Status.FAILED, observed_statuses)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch("apps.integrations.tasks.task_sync_data_source.delay")
    def test_idempotency_pending_creates_single_task_run(self, mock_delay):
        mock_delay.return_value.id = "celery-id-1"
        run1, created1 = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="idem:pending",
            data_source_id=str(self.ds_a.id),
        )
        run2, created2 = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="idem:pending",
            data_source_id=str(self.ds_a.id),
        )

        self.assertTrue(created1)
        self.assertFalse(created2)
        self.assertEqual(run1.id, run2.id)
        self.assertEqual(
            BackgroundTaskRun.objects.filter(
                organization=self.org_a, idempotency_key="idem:pending"
            ).count(),
            1,
        )
        mock_delay.assert_called_once()

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch("apps.integrations.tasks.task_sync_data_source.delay")
    def test_duplicate_prevention_when_running_returns_existing(self, mock_delay):
        existing = BackgroundTaskRun.objects.create(
            organization=self.org_a,
            task_name="sync_data_source",
            idempotency_key="idem:running",
            status=BackgroundTaskRun.Status.RUNNING,
        )

        run, created = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="idem:running",
            data_source_id=str(self.ds_a.id),
        )

        self.assertFalse(created)
        self.assertEqual(run.id, existing.id)
        mock_delay.assert_not_called()

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=0)
    def test_organization_isolation_cross_org_task_fails(self):
        task_run, created = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="isolation:cross-org",
            data_source_id=str(self.ds_b.id),
        )

        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(Employee.objects.filter(organization=self.org_b).count(), 0)
        self.assertEqual(Employee.objects.filter(organization=self.org_a).count(), 0)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=2)
    @patch("apps.integrations.tasks._run_sync_for_source", side_effect=RuntimeError("Transient"))
    def test_retry_behavior_records_retrying_state_then_fails(self, _mock_sync):
        observed_statuses = []
        original_save = BackgroundTaskRun.save

        def tracking_save(instance, *args, **kwargs):
            observed_statuses.append(instance.status)
            return original_save(instance, *args, **kwargs)

        with patch.object(BackgroundTaskRun, "save", autospec=True, side_effect=tracking_save):
            task_run, _ = dispatch_background_task(
                task_sync_data_source,
                self.org_a,
                task_name="sync_data_source",
                idempotency_key="retry:test",
                data_source_id=str(self.ds_a.id),
            )

        task_run.refresh_from_db()
        self.assertIn(BackgroundTaskRun.Status.RETRYING, observed_statuses)
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.FAILED)
        self.assertEqual(task_run.retry_count, 2)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_task_sync_data_source(self):
        task_run, created = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="all7:sync",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertEqual(Employee.objects.filter(data_source=self.ds_a).count(), 2)
        self.assertEqual(Assignment.objects.filter(data_source=self.ds_a).count(), 3)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_task_extract_employees(self):
        task_run, created = dispatch_background_task(
            task_extract_employees,
            self.org_a,
            task_name="extract_employees",
            idempotency_key="all7:extract_emp",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertTrue(task_run.result_json["success"])
        self.assertEqual(task_run.result_json["employee_count"], 2)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_task_extract_assignments(self):
        task_run, created = dispatch_background_task(
            task_extract_assignments,
            self.org_a,
            task_name="extract_assignments",
            idempotency_key="all7:extract_asg",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertTrue(task_run.result_json["success"])
        self.assertEqual(task_run.result_json["assignment_count"], 3)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_task_run_validation_scan(self):
        ValidationRule.objects.create(
            organization=self.org_a,
            rule_code="MISSING_EMAIL",
            name="Missing Email",
            severity=ValidationRule.Severity.HIGH,
            is_active=True,
        )
        Employee.objects.create(
            organization=self.org_a,
            data_source=self.ds_a,
            external_record_id="EMP-VAL-1",
            employee_number="E100",
            full_name="Test Employee",
            email="",
        )
        task_run, created = dispatch_background_task(
            task_run_validation_scan,
            self.org_a,
            task_name="run_validation_scan",
            idempotency_key="all7:validation",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertEqual(task_run.result_json["records_scanned"], 1)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_task_run_reconciliation(self):
        Employee.objects.create(
            organization=self.org_a,
            data_source=self.ds_a,
            external_record_id="REC-A-1",
            employee_number="E200",
            full_name="Alice Smith",
            email="alice@example.test",
            department="Engineering",
        )
        Employee.objects.create(
            organization=self.org_a,
            data_source=self.ds_a2,
            external_record_id="REC-B-1",
            employee_number="E200",
            full_name="Alice Smith",
            email="alice@example.test",
            department="Finance",
        )
        task_run, created = dispatch_background_task(
            task_run_reconciliation,
            self.org_a,
            task_name="run_reconciliation",
            idempotency_key="all7:reconciliation",
            source_a_id=str(self.ds_a.id),
            source_b_id=str(self.ds_a2.id),
            name="Celery Recon Test",
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertEqual(ReconciliationJob.objects.filter(organization=self.org_a).count(), 1)
        self.assertGreaterEqual(task_run.result_json["mismatch_count"], 1)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    @patch("apps.quality.tasks.GeminiInvestigationService.analyze_issue")
    def test_task_run_ai_investigation(self, mock_analyze):
        mock_analyze.return_value = {
            "issue_type": "SYNC_FAILURE",
            "severity": "HIGH",
            "confidence": 0.92,
            "investigation_summary": "Mocked AI investigation summary",
            "status": "COMPLETED",
            "model_used": "gemini-mock",
            "confirmed_facts": ["Fact 1"],
            "possible_causes": ["Cause 1"],
            "evidence_references": ["Ref 1"],
            "recommended_actions": ["Action 1"],
            "technical_report_markdown": "# Mock Report",
        }
        task_run, created = dispatch_background_task(
            task_run_ai_investigation,
            self.org_a,
            task_name="run_ai_investigation",
            idempotency_key="all7:ai_inv",
            title="Mock Sync Issue",
            issue_type="SYNC_FAILURE",
            prompt_summary="Investigate mock sync issue",
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        mock_analyze.assert_called_once()
        self.assertEqual(AIInvestigation.objects.filter(organization=self.org_a).count(), 1)
        self.assertEqual(task_run.result_json["status"], "COMPLETED")

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    @patch("apps.quality.tasks.build_pdf_report", return_value=b"%PDF-1.4 mocked")
    def test_task_generate_pdf_report(self, mock_pdf):
        task_run, created = dispatch_background_task(
            task_generate_pdf_report,
            self.org_a,
            task_name="generate_pdf_report",
            idempotency_key="all7:pdf",
            report_type="EXECUTIVE_SUMMARY",
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        mock_pdf.assert_called_once_with(self.org_a, "EXECUTIVE_SUMMARY")
        self.assertEqual(task_run.result_json["report_type"], "EXECUTIVE_SUMMARY")
        self.assertEqual(task_run.result_json["byte_size"], len(b"%PDF-1.4 mocked"))

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_mock_hris_with_synthetic_payload_syncs_employees(self):
        ds_payload = DataSource.objects.create(
            organization=self.org_a,
            name="Mock HRIS Payload",
            source_type=DataSource.SourceType.MOCK_HRIS,
            config_json={
                "mock_employees": [
                    {
                        "external_record_id": "MOCK-EXT-1",
                        "employee_number": "MOCK-EMP-1",
                        "first_name": "Jane",
                        "last_name": "Doe",
                        "email": "jane.doe@example.com",
                        "department": "People Ops",
                        "salary_amount": "95000.00",
                    }
                ]
            },
        )
        task_run, created = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="mock-hris:payload",
            data_source_id=str(ds_payload.id),
        )
        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertGreaterEqual(task_run.result_json.get("records_extracted", 0), 1)
        self.assertGreaterEqual(task_run.result_json.get("records_created", 0), 1)
        self.assertEqual(
            Employee.objects.filter(organization=self.org_a, data_source=ds_payload).count(),
            1,
        )
        self.assertEqual(
            Employee.objects.filter(organization=self.org_b, data_source=ds_payload).count(),
            0,
        )


class CeleryRedisBrokerIntegrationTests(TestCase):
    """Integration test that dispatches a task to a live Redis broker when available."""

    def setUp(self):
        self.org = Organization.objects.create(name="Redis Org", slug="redis-org")
        self.ds = DataSource.objects.create(
            organization=self.org,
            name="Redis Mock Source",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            config_json={"mock_mode": True},
        )

    def test_real_redis_broker_dispatch(self):
        from django.conf import settings

        broker_url = getattr(settings, "CELERY_BROKER_URL", "") or "redis://localhost:6379/0"
        try:
            client = redis.Redis.from_url(
                broker_url, socket_connect_timeout=0.5, socket_timeout=0.5
            )
            client.ping()
        except Exception:
            self.skipTest("Redis not available")

        self.assertIn(task_sync_data_source.name, task_sync_data_source.app.tasks)
        queue_name = task_sync_data_source.app.conf.task_default_queue or "celery"
        task_run = None
        try:
            with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
                task_run, created = dispatch_background_task(
                    task_sync_data_source,
                    self.org,
                    task_name="sync_data_source",
                    idempotency_key="redis-live:sync",
                    data_source_id=str(self.ds.id),
                )

            self.assertTrue(created)
            self.assertEqual(
                task_run.status,
                BackgroundTaskRun.Status.PENDING,
                msg=f"Expected PENDING, got {task_run.status}: {task_run.error_message}",
            )
            self.assertTrue(bool(task_run.celery_task_id))
            matching_messages = [
                raw_msg
                for raw_msg in client.lrange(queue_name, 0, -1)
                if task_run.celery_task_id.encode() in raw_msg
            ]
            self.assertEqual(
                len(matching_messages),
                1,
                msg=f"Expected 1 queued message for {task_run.celery_task_id} in '{queue_name}'",
            )
        finally:
            if task_run and task_run.celery_task_id:
                for raw_msg in client.lrange(queue_name, 0, -1):
                    if task_run.celery_task_id.encode() in raw_msg:
                        client.lrem(queue_name, 1, raw_msg)
                        break
