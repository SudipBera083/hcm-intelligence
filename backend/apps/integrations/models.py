from django.conf import settings
from django.db import models

from apps.accounts.base_models import TimeStampedUUIDModel
from apps.accounts.models import Organization


class DataSource(TimeStampedUUIDModel):
    """External or mock HR system connected to an organization."""

    class SourceType(models.TextChoices):
        ORACLE_FUSION_HCM = "ORACLE_FUSION_HCM", "Oracle Fusion HCM"
        GENERIC_REST = "GENERIC_REST", "Generic REST API"
        MOCK_HRIS = "MOCK_HRIS", "Mock HRIS Connector"

    class AuthType(models.TextChoices):
        NONE = "NONE", "None"
        API_KEY = "API_KEY", "API Key (Env Ref)"
        BASIC = "BASIC", "Basic Auth (Env Ref)"
        OAUTH2 = "OAUTH2", "OAuth 2.0 (Env Ref)"
        ENV_CREDENTIALS = "ENV_CREDENTIALS", "Environment Variables"

    class ConnectionStatus(models.TextChoices):
        CONNECTED = "CONNECTED", "Connected"
        DISCONNECTED = "DISCONNECTED", "Disconnected"
        ERROR = "ERROR", "Error"
        UNCONFIGURED = "UNCONFIGURED", "Unconfigured"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="data_sources"
    )
    name = models.CharField(max_length=150)
    source_type = models.CharField(max_length=32, choices=SourceType.choices)
    base_url = models.URLField(max_length=500, blank=True, default="")
    auth_type = models.CharField(
        max_length=32, choices=AuthType.choices, default=AuthType.NONE
    )
    # Name of environment variable prefix (e.g., "ORACLE_HCM"), never raw secrets
    credential_env_prefix = models.CharField(max_length=100, blank=True, default="")
    config_json = models.JSONField(default=dict, blank=True)
    connection_status = models.CharField(
        max_length=20,
        choices=ConnectionStatus.choices,
        default=ConnectionStatus.UNCONFIGURED,
    )
    last_synced_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"], name="uniq_datasource_org_name"
            )
        ]
        indexes = [
            models.Index(fields=["organization", "source_type"]),
            models.Index(fields=["organization", "connection_status"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} [{self.source_type}]"


class IntegrationExecution(TimeStampedUUIDModel):
    """Tracks integration sync runs, durations, record counts, and retry history."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        SUCCESS = "SUCCESS", "Success"
        FAILED = "FAILED", "Failed"
        PARTIAL = "PARTIAL", "Partial Success"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="integration_executions"
    )
    data_source = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="executions"
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    records_extracted = models.PositiveIntegerField(default=0)
    records_created = models.PositiveIntegerField(default=0)
    records_updated = models.PositiveIntegerField(default=0)
    records_unchanged = models.PositiveIntegerField(default=0)
    records_processed = models.PositiveIntegerField(default=0)
    records_failed = models.PositiveIntegerField(default=0)
    retry_count = models.PositiveSmallIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    metadata_json = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["data_source", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.data_source.name} - {self.status} ({self.created_at:%Y-%m-%d %H:%M})"


class AuditLog(TimeStampedUUIDModel):
    """Immutable audit trail for security, integration, and investigation events."""

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="audit_logs"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100)
    resource_type = models.CharField(max_length=80)
    resource_id = models.CharField(max_length=100, blank=True, default="")
    details_json = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "-created_at"]),
            models.Index(fields=["organization", "resource_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.action} on {self.resource_type} ({self.resource_id})"


class BackgroundTaskRun(TimeStampedUUIDModel):
    """Tracks Celery asynchronous task executions, retries, durations, and idempotency."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        RETRYING = "RETRYING", "Retrying"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="background_tasks"
    )
    celery_task_id = models.CharField(max_length=120, blank=True, default="", db_index=True)
    task_name = models.CharField(max_length=100, db_index=True)
    idempotency_key = models.CharField(max_length=180, blank=True, default="", db_index=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    retry_count = models.PositiveSmallIntegerField(default=0)
    max_retries = models.PositiveSmallIntegerField(default=3)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    result_json = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default="")
    recovered_at = models.DateTimeField(null=True, blank=True)
    recovery_reason = models.TextField(blank=True, default="")
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="triggered_tasks",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "idempotency_key"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "idempotency_key"],
                condition=models.Q(status__in=["PENDING", "RUNNING", "RETRYING"])
                & ~models.Q(idempotency_key=""),
                name="uniq_active_task_idempotency_per_org",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.task_name} [{self.status}]"


class SyncSchedule(TimeStampedUUIDModel):
    """Configurable synchronization schedule per DataSource."""

    class Frequency(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        HOURLY = "HOURLY", "Hourly"
        DAILY = "DAILY", "Daily"
        WEEKLY = "WEEKLY", "Weekly"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="sync_schedules"
    )
    data_source = models.OneToOneField(
        DataSource, on_delete=models.CASCADE, related_name="sync_schedule"
    )
    frequency = models.CharField(
        max_length=16, choices=Frequency.choices, default=Frequency.MANUAL
    )
    is_enabled = models.BooleanField(default=False)
    last_run_at = models.DateTimeField(null=True, blank=True)
    next_run_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["data_source__name"]
        indexes = [
            models.Index(fields=["organization", "is_enabled"]),
        ]

    def __str__(self) -> str:
        return f"{self.data_source.name} ({self.frequency})"


class WebhookEndpoint(TimeStampedUUIDModel):
    """Organization-scoped outbound webhook endpoint configuration."""

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="webhook_endpoints"
    )
    name = models.CharField(max_length=120)
    url = models.URLField(max_length=500)
    # Name of env var or masked internal signing secret (never exposed in API responses)
    signing_secret = models.CharField(max_length=255, blank=True, default="")
    events_json = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    timeout_seconds = models.PositiveSmallIntegerField(default=5)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["organization", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.url})"


class WebhookDelivery(TimeStampedUUIDModel):
    """Tracks outbound webhook delivery attempts, HMAC signatures, and retries."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        DELIVERED = "DELIVERED", "Delivered"
        FAILED = "FAILED", "Failed"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="webhook_deliveries"
    )
    endpoint = models.ForeignKey(
        WebhookEndpoint, on_delete=models.CASCADE, related_name="deliveries"
    )
    event_type = models.CharField(max_length=64)
    payload_json = models.JSONField(default=dict, blank=True)
    signature_header = models.CharField(max_length=128, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    retry_count = models.PositiveSmallIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["endpoint", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} -> {self.endpoint.name} [{self.status}]"
