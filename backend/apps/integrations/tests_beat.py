from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import Organization
from apps.employees.models import Employee
from apps.integrations.models import BackgroundTaskRun, DataSource, SyncSchedule
from apps.integrations.tasks import (
    compute_next_run,
    dispatch_background_task,
    task_run_scheduled_sync,
)


class CeleryBeatVerificationTests(TestCase):
    """Verification suite for SyncSchedule, compute_next_run, and scheduled sync tasks."""

    def setUp(self):
        self.org = Organization.objects.create(name="Beat Org", slug="beat-org")
        self.ds_hourly = DataSource.objects.create(
            organization=self.org,
            name="Hourly Source",
            source_type=DataSource.SourceType.ORACLE_FUSION_HCM,
            config_json={"mock_mode": True},
        )
        self.ds_daily = DataSource.objects.create(
            organization=self.org,
            name="Daily Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_weekly = DataSource.objects.create(
            organization=self.org,
            name="Weekly Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )

    def test_sync_schedule_creation_frequencies(self):
        hourly = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_hourly,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=True,
        )
        daily = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_daily,
            frequency=SyncSchedule.Frequency.DAILY,
            is_enabled=True,
        )
        weekly = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_weekly,
            frequency=SyncSchedule.Frequency.WEEKLY,
            is_enabled=False,
        )

        self.assertEqual(hourly.frequency, SyncSchedule.Frequency.HOURLY)
        self.assertEqual(daily.frequency, SyncSchedule.Frequency.DAILY)
        self.assertEqual(weekly.frequency, SyncSchedule.Frequency.WEEKLY)
        self.assertEqual(SyncSchedule.objects.filter(organization=self.org).count(), 3)

    def test_compute_next_run_calculates_expected_timestamps(self):
        base = timezone.now().replace(microsecond=0)

        self.assertEqual(
            compute_next_run(SyncSchedule.Frequency.HOURLY, base),
            base + timedelta(hours=1),
        )
        self.assertEqual(
            compute_next_run(SyncSchedule.Frequency.DAILY, base),
            base + timedelta(days=1),
        )
        self.assertEqual(
            compute_next_run(SyncSchedule.Frequency.WEEKLY, base),
            base + timedelta(weeks=1),
        )
        self.assertIsNone(compute_next_run(SyncSchedule.Frequency.MANUAL, base))

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_disabled_schedule_is_skipped(self):
        sched = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_hourly,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=False,
        )
        task_run, created = dispatch_background_task(
            task_run_scheduled_sync,
            self.org,
            task_name="scheduled_sync",
            idempotency_key=f"schedule:{sched.id}:disabled",
            schedule_id=str(sched.id),
        )

        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertEqual(task_run.result_json.get("skipped"), True)
        self.assertEqual(Employee.objects.filter(data_source=self.ds_hourly).count(), 0)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_enabled_schedule_triggers_sync_and_updates_timestamps(self):
        sched = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_hourly,
            frequency=SyncSchedule.Frequency.DAILY,
            is_enabled=True,
        )
        task_run, created = dispatch_background_task(
            task_run_scheduled_sync,
            self.org,
            task_name="scheduled_sync",
            idempotency_key=f"schedule:{sched.id}:enabled",
            schedule_id=str(sched.id),
        )

        self.assertTrue(created)
        task_run.refresh_from_db()
        self.assertEqual(task_run.status, BackgroundTaskRun.Status.COMPLETED)
        self.assertEqual(task_run.result_json.get("status"), "SUCCESS")
        self.assertEqual(Employee.objects.filter(data_source=self.ds_hourly).count(), 2)

        sched.refresh_from_db()
        self.assertIsNotNone(sched.last_run_at)
        self.assertIsNotNone(sched.next_run_at)
        self.assertAlmostEqual(
            (sched.next_run_at - sched.last_run_at).total_seconds(),
            timedelta(days=1).total_seconds(),
            delta=2,
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch("apps.integrations.tasks.task_run_scheduled_sync.delay")
    def test_overlapping_schedule_task_prevented(self, mock_delay):
        sched = SyncSchedule.objects.create(
            organization=self.org,
            data_source=self.ds_hourly,
            frequency=SyncSchedule.Frequency.HOURLY,
            is_enabled=True,
        )
        idem_key = f"sync:{self.ds_hourly.id}"
        existing = BackgroundTaskRun.objects.create(
            organization=self.org,
            task_name="scheduled_sync",
            idempotency_key=idem_key,
            status=BackgroundTaskRun.Status.RUNNING,
        )

        task_run, created = dispatch_background_task(
            task_run_scheduled_sync,
            self.org,
            task_name="scheduled_sync",
            idempotency_key=idem_key,
            schedule_id=str(sched.id),
        )

        self.assertFalse(created)
        self.assertEqual(task_run.id, existing.id)
        mock_delay.assert_not_called()
