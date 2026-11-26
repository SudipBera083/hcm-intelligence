from rest_framework import serializers

from .models import AuditLog, DataSource, IntegrationExecution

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
            "last_synced_at",
            "is_active",
            "employee_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "connection_status",
            "last_synced_at",
            "employee_count",
            "created_at",
            "updated_at",
        ]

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
