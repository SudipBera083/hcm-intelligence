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
