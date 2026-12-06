from rest_framework import serializers

from .models import (
    AuditLog,
    BackgroundTaskRun,
    DataSource,
    IntegrationExecution,
    SyncSchedule,
    WebhookDelivery,
    WebhookEndpoint,
)
from .webhooks import validate_webhook_url

SENSITIVE_KEYS = {"password", "secret", "token", "api_key", "authorization", "client_secret"}


def mask_sensitive_dict(data: dict) -> dict:
    """Recursively mask any credential-like keys before returning config_json."""
    if not isinstance(data, dict):
        return {}
    masked = {}
    for key, value in data.items():
        if any(s in str(key).lower() for s in SENSITIVE_KEYS):
            masked[key] = "********" if value else ""
        elif isinstance(value, dict):
            masked[key] = mask_sensitive_dict(value)
        else:
            masked[key] = value
    return masked


class DataSourceSerializer(serializers.ModelSerializer):
    employee_count = serializers.IntegerField(read_only=True, default=0)
    connection_mode = serializers.SerializerMethodField()
    last_execution = serializers.SerializerMethodField()

    class Meta:
        model = DataSource
        fields = [
            "id",
            "name",
            "source_type",
            "base_url",
            "auth_type",
            "credential_env_prefix",
            "config_json",
            "connection_status",
            "connection_mode",
            "last_synced_at",
            "last_execution",
            "is_active",
            "employee_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "connection_status",
            "connection_mode",
            "last_synced_at",
            "last_execution",
            "employee_count",
            "created_at",
            "updated_at",
        ]

    def get_connection_mode(self, obj: DataSource) -> str:
        if obj.source_type == DataSource.SourceType.MOCK_HRIS:
            return "mock"
        if (obj.config_json or {}).get("mock_mode"):
            return "mock"
        return "live"

    def get_last_execution(self, obj: DataSource):
        prefetched = getattr(obj, "_prefetched_executions", None)
        latest = prefetched[0] if prefetched else obj.executions.order_by("-created_at").first()
        if not latest:
            return None
        return {
            "id": str(latest.id),
            "status": latest.status,
            "completed_at": latest.completed_at,
            "duration_ms": latest.duration_ms,
            "records_extracted": latest.records_extracted,
            "records_created": latest.records_created,
            "records_updated": latest.records_updated,
            "records_unchanged": latest.records_unchanged,
            "records_failed": latest.records_failed,
        }

    def validate_config_json(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("config_json must be a JSON object.")
        for key in value.keys():
            if any(s in str(key).lower() for s in SENSITIVE_KEYS):
                raise serializers.ValidationError(
                    f"Sensitive credential '{key}' must not be stored in config_json. "
                    "Use environment variables via credential_env_prefix instead."
                )
        return value

    def to_representation(self, instance):
        rep = super().to_representation(instance)
        rep["config_json"] = mask_sensitive_dict(rep.get("config_json") or {})
        return rep


class IntegrationExecutionSerializer(serializers.ModelSerializer):
    data_source_name = serializers.CharField(source="data_source.name", read_only=True)
    data_source_type = serializers.CharField(source="data_source.source_type", read_only=True)

    class Meta:
        model = IntegrationExecution
        fields = [
            "id",
            "data_source",
            "data_source_name",
            "data_source_type",
            "status",
            "started_at",
            "completed_at",
            "duration_ms",
            "records_extracted",
            "records_created",
            "records_updated",
            "records_unchanged",
            "records_processed",
            "records_failed",
            "retry_count",
            "error_message",
            "metadata_json",
            "created_at",
        ]
        read_only_fields = fields


class AuditLogSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(
        source="actor.username", read_only=True, default="system"
    )

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor_username",
            "action",
            "resource_type",
            "resource_id",
            "details_json",
            "ip_address",
            "created_at",
        ]
        read_only_fields = fields


class BackgroundTaskRunSerializer(serializers.ModelSerializer):
    triggered_by_username = serializers.CharField(
        source="triggered_by.username", read_only=True, default=""
    )

    class Meta:
        model = BackgroundTaskRun
        fields = [
            "id",
            "celery_task_id",
            "task_name",
            "idempotency_key",
            "status",
            "retry_count",
            "max_retries",
            "started_at",
            "completed_at",
            "duration_ms",
            "result_json",
            "error_message",
            "triggered_by_username",
            "created_at",
        ]
        read_only_fields = fields


class SyncScheduleSerializer(serializers.ModelSerializer):
    data_source_name = serializers.CharField(source="data_source.name", read_only=True)

    class Meta:
        model = SyncSchedule
        fields = [
            "id",
            "data_source",
            "data_source_name",
            "frequency",
            "is_enabled",
            "last_run_at",
            "next_run_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "last_run_at", "next_run_at", "created_at", "updated_at"]

    def validate_data_source(self, value: DataSource) -> DataSource:
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            if value.organization_id != request.user.organization_id:
                raise serializers.ValidationError(
                    "DataSource does not belong to your organization."
                )
        return value


class WebhookEndpointSerializer(serializers.ModelSerializer):
    signing_secret = serializers.CharField(
        write_only=True, required=False, allow_blank=True, default=""
    )
    has_signing_secret = serializers.SerializerMethodField()

    class Meta:
        model = WebhookEndpoint
        fields = [
            "id",
            "name",
            "url",
            "signing_secret",
            "has_signing_secret",
            "events_json",
            "is_active",
            "timeout_seconds",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "has_signing_secret", "created_at", "updated_at"]

    def get_has_signing_secret(self, obj: WebhookEndpoint) -> bool:
        return bool(obj.signing_secret)

    def validate_url(self, value: str) -> str:
        try:
            return validate_webhook_url(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc


class WebhookDeliverySerializer(serializers.ModelSerializer):
    endpoint_name = serializers.CharField(source="endpoint.name", read_only=True)

    class Meta:
        model = WebhookDelivery
        fields = [
            "id",
            "endpoint",
            "endpoint_name",
            "event_type",
            "payload_json",
            "signature_header",
            "status",
            "http_status",
            "retry_count",
            "error_message",
            "delivered_at",
            "created_at",
        ]
        read_only_fields = fields
