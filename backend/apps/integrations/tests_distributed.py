from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.integrations.models import (
    AuditLog,
    BackgroundTaskRun,
    DataSource,
    SyncSchedule,
)
from apps.integrations.tasks import (
    WORKER_HEALTH_CACHE_KEY,
    check_celery_workers_health,
    dispatch_background_task,
    recover_stale_running_tasks,
    task_dispatch_due_schedules,
    task_sync_data_source,
)


class TransactionSafeIdempotencyTests(TestCase):
    """Day 10 Phase 1: DB-enforced active idempotency & redispatch lifecycle."""

    def setUp(self):
        self.org_a = Organization.objects.create(name="Dist Org A", slug="dist-org-a")
        self.org_b = Organization.objects.create(name="Dist Org B", slug="dist-org-b")
        self.ds_a = DataSource.objects.create(
            organization=self.org_a,
            name="Dist Source A",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_b = DataSource.objects.create(
            organization=self.org_b,
            name="Dist Source B",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch("apps.integrations.tasks.task_sync_data_source.delay")
    def test_duplicate_active_task_dispatch_returns_existing(self, mock_delay):
        mock_delay.return_value.id = "celery-1"
        run1, created1 = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="sync:shared-key",
            data_source_id=str(self.ds_a.id),
        )
        run2, created2 = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="sync:shared-key",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created1)
        self.assertFalse(created2)
        self.assertEqual(run1.id, run2.id)
        mock_delay.assert_called_once()

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_completed_task_allows_redispatch_with_same_key(self):
        run1, created1 = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="sync:reusable",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created1)
        self.assertEqual(run1.status, BackgroundTaskRun.Status.COMPLETED)

        run2, created2 = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="sync:reusable",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created2)
        self.assertNotEqual(run1.id, run2.id)
        self.assertEqual(
            BackgroundTaskRun.objects.filter(
                organization=self.org_a, idempotency_key="sync:reusable"
            ).count(),
            2,
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True, CELERY_TASK_MAX_RETRIES=0)
    @patch("apps.integrations.tasks._run_sync_for_source", side_effect=RuntimeError("Fail once"))
    def test_failed_task_allows_redispatch_with_same_key(self, mock_sync):
        run1, created1 = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="sync:retryable",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created1)
        self.assertEqual(run1.status, BackgroundTaskRun.Status.FAILED)

        mock_sync.side_effect = None
        mock_sync.return_value = {"status": "SUCCESS"}
        run2, created2 = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="sync:retryable",
            data_source_id=str(self.ds_a.id),
        )
        self.assertTrue(created2)
        self.assertNotEqual(run1.id, run2.id)
        self.assertEqual(run2.status, BackgroundTaskRun.Status.COMPLETED)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch("apps.integrations.tasks.task_sync_data_source.delay")
    def test_different_organizations_can_use_same_idempotency_key(self, mock_delay):
        mock_delay.return_value.id = "celery-multi"
        run_a, created_a = dispatch_background_task(
            task_sync_data_source,
            self.org_a,
            task_name="sync_data_source",
            idempotency_key="sync:global-name",
            data_source_id=str(self.ds_a.id),
        )
        run_b, created_b = dispatch_background_task(
            task_sync_data_source,
            self.org_b,
            task_name="sync_data_source",
            idempotency_key="sync:global-name",
            data_source_id=str(self.ds_b.id),
        )
        self.assertTrue(created_a)
        self.assertTrue(created_b)
        self.assertNotEqual(run_a.id, run_b.id)

    def test_db_partial_unique_constraint_rejects_duplicate_active_row(self):
        BackgroundTaskRun.objects.create(
            organization=self.org_a,
            task_name="sync_data_source",
            idempotency_key="db:unique",
            status=BackgroundTaskRun.Status.RUNNING,
        )
        with self.assertRaises(IntegrityError):
            BackgroundTaskRun.objects.create(
                organization=self.org_a,
                task_name="sync_data_source",
                idempotency_key="db:unique",
                status=BackgroundTaskRun.Status.PENDING,
            )


class BeatDispatcherTests(TestCase):
    """Day 10 Phase 2: Periodic Celery Beat schedule dispatcher."""

    def setUp(self):
        self.org = Organization.objects.create(name="Poller Org", slug="poller-org")
        self.ds_due = DataSource.objects.create(
            organization=self.org,
            name="Due Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_disabled = DataSource.objects.create(
            organization=self.org,
            name="Disabled Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_future = DataSource.objects.create(
            organization=self.org,
            name="Future Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_periodic_dispatcher_selects_due_only_and_skips_disabled_and_future(self):
        now = timezone.now()
        due_sched = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_due,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=True,
            next_run_at=now - timedelta(minutes=5),
        )
        disabled_sched = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_disabled,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=False,
            next_run_at=now - timedelta(minutes=5),
        )
        future_sched = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_future,
            frequency=SyncSchedule.Frequency.DAILY,
            is_enabled=True,
            next_run_at=now + timedelta(hours=4),
        )

        res = task_dispatch_due_schedules.apply().get()
        self.assertEqual(res["checked"], 1)
        self.assertEqual(res["dispatched"], 1)
        self.assertEqual(res["errors"], [])

        due_sched.refresh_from_db()
        disabled_sched.refresh_from_db()
        future_sched.refresh_from_db()

        self.assertIsNotNone(due_sched.last_run_at)
        self.assertGreater(due_sched.next_run_at, now)
        self.assertIsNone(disabled_sched.last_run_at)
        self.assertIsNone(future_sched.last_run_at)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch("apps.integrations.tasks.task_run_scheduled_sync.delay")
    def test_overlapping_schedule_execution_is_prevented(self, mock_delay):
        now = timezone.now()
        sched = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_due,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=True,
            next_run_at=now - timedelta(minutes=1),
        )
        BackgroundTaskRun.objects.create(
            organization=self.org,
            task_name="scheduled_sync",
            idempotency_key=f"schedule:{sched.id}",
            status=BackgroundTaskRun.Status.RUNNING,
        )

        res = task_dispatch_due_schedules.apply().get()
        self.assertEqual(res["dispatched"], 0)
        self.assertEqual(res["skipped"], 1)
        mock_delay.assert_not_called()

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_individual_schedule_failure_does_not_stop_poller(self):
        now = timezone.now()
        sched_1 = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_due,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=True,
            next_run_at=now - timedelta(minutes=2),
        )
        sched_2 = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_future,
            frequency=SyncSchedule.Frequency.DAILY,
            is_enabled=True,
            next_run_at=now - timedelta(minutes=2),
        )

        def flaky_dispatch(task_fn, org, task_name, idempotency_key, **kwargs):
            if str(sched_1.id) in idempotency_key:
                raise RuntimeError("Simulated single schedule failure")
            return BackgroundTaskRun.objects.create(
                organization=org,
                task_name=task_name,
                idempotency_key=idempotency_key,
                status=BackgroundTaskRun.Status.COMPLETED,
            ), True

        with patch("apps.integrations.tasks.dispatch_background_task", side_effect=flaky_dispatch):
            res = task_dispatch_due_schedules.apply().get()

        self.assertEqual(res["checked"], 2)
        self.assertEqual(res["dispatched"], 1)
        self.assertEqual(len(res["errors"]), 1)
        self.assertEqual(res["errors"][0]["schedule_id"], str(sched_1.id))


class MonitoringAndRecoveryTests(APITestCase):
    """Day 10 Phases 3 & 4: Monitoring accuracy and stale task recovery."""

    def setUp(self):
        cache.delete(WORKER_HEALTH_CACHE_KEY)
        self.org_a = Organization.objects.create(name="Mon Org A", slug="mon-org-a")
        self.org_b = Organization.objects.create(name="Mon Org B", slug="mon-org-b")
        self.user_a = User.objects.create_user(
            username="mon_user_a", password="Password123!", organization=self.org_a
        )
        self.client.force_authenticate(user=self.user_a)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_monitoring_eager_mode_does_not_claim_workers_or_redis_available(self):
        BackgroundTaskRun.objects.create(
            organization=self.org_a, task_name="t1", status=BackgroundTaskRun.Status.PENDING
        )
        BackgroundTaskRun.objects.create(
            organization=self.org_a, task_name="t2", status=BackgroundTaskRun.Status.RUNNING
        )
        BackgroundTaskRun.objects.create(
            organization=self.org_a, task_name="t3", status=BackgroundTaskRun.Status.RETRYING
        )

        res = self.client.get(reverse("monitoring-summary"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["pending_tasks"], 1)
        self.assertEqual(res.data["running_tasks"], 1)
        self.assertEqual(res.data["retrying_tasks"], 1)
        self.assertFalse(res.data["redis_available"])
        self.assertEqual(res.data["active_workers"], 0)
        self.assertFalse(res.data["worker_status"]["verified"])
        self.assertTrue(res.data["worker_status"]["eager_mode"])

    @override_settings(
        CELERY_TASK_ALWAYS_EAGER=False,
        CELERY_BROKER_URL="redis://:supersecret@localhost:6399/0",
    )
    @patch("apps.integrations.tasks.redis.Redis.from_url")
    def test_monitoring_redis_unavailable_degrades_safely_without_leaking_credentials(
        self, mock_redis_from_url
    ):
        mock_redis_from_url.return_value.ping.side_effect = ConnectionError("refused")
        res = self.client.get(reverse("monitoring-summary"))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(res.data["redis_available"])
        self.assertEqual(res.data["active_workers"], 0)
        self.assertFalse(res.data["worker_status"]["verified"])
        self.assertNotIn("supersecret", str(res.data))

        worker_health = check_celery_workers_health()
        self.assertFalse(worker_health["available"])
        self.assertFalse(worker_health["verified"])

    def test_stale_task_recovery_is_org_aware_and_auditable(self):
        now = timezone.now()
        stale_a = BackgroundTaskRun.objects.create(
            organization=self.org_a,
            task_name="sync_data_source",
            idempotency_key="stale-a",
            status=BackgroundTaskRun.Status.RUNNING,
            started_at=now - timedelta(hours=2),
        )
        fresh_a = BackgroundTaskRun.objects.create(
            organization=self.org_a,
            task_name="sync_data_source",
            idempotency_key="fresh-a",
            status=BackgroundTaskRun.Status.RUNNING,
            started_at=now - timedelta(minutes=2),
        )
        stale_b = BackgroundTaskRun.objects.create(
            organization=self.org_b,
            task_name="sync_data_source",
            idempotency_key="stale-b",
            status=BackgroundTaskRun.Status.RUNNING,
            started_at=now - timedelta(hours=2),
        )

        recovered = recover_stale_running_tasks(
            organization=self.org_a, stale_after_seconds=1800, actor=self.user_a
        )
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0].id, stale_a.id)

        stale_a.refresh_from_db()
        fresh_a.refresh_from_db()
        stale_b.refresh_from_db()

        self.assertEqual(stale_a.status, BackgroundTaskRun.Status.FAILED)
        self.assertIsNotNone(stale_a.recovered_at)
        self.assertIn("no automatic retry", stale_a.recovery_reason)
        self.assertEqual(fresh_a.status, BackgroundTaskRun.Status.RUNNING)
        self.assertEqual(stale_b.status, BackgroundTaskRun.Status.RUNNING)
        self.assertEqual(
            AuditLog.objects.filter(
                organization=self.org_a, action="STALE_TASK_RECOVERED"
            ).count(),
            1,
        )

        # Second pass must not double-recover
        recovered_again = recover_stale_running_tasks(
            organization=self.org_a, stale_after_seconds=1800, actor=self.user_a
        )
        self.assertEqual(len(recovered_again), 0)
