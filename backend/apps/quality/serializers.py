from rest_framework import serializers

from .models import (
    AIInvestigation,
    DataDriftRecord,
    EmployeeMatch,
    IntegrationSLAPolicy,
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)


class ValidationRuleSerializer(serializers.ModelSerializer):
    open_failure_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = ValidationRule
        fields = [
            "id",
            "rule_code",
            "name",
            "description",
            "category",
            "severity",
            "target_field",
            "rule_config_json",
            "is_active",
            "open_failure_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "open_failure_count", "created_at", "updated_at"]


class ValidationResultSerializer(serializers.ModelSerializer):
    rule_code = serializers.CharField(source="rule.rule_code", read_only=True)
    rule_name = serializers.CharField(source="rule.name", read_only=True)
    data_source_name = serializers.CharField(source="data_source.name", read_only=True)

    class Meta:
        model = ValidationResult
        fields = [
            "id",
            "data_source",
            "data_source_name",
            "employee",
            "rule",
            "rule_code",
            "rule_name",
            "employee_identifier",
            "severity",
            "error_description",
            "field_name",
            "actual_value",
            "status",
            "detected_at",
        ]
        read_only_fields = [
            "id",
            "data_source",
            "employee",
            "rule",
            "employee_identifier",
            "severity",
            "error_description",
            "field_name",
            "actual_value",
            "detected_at",
        ]


class ReconciliationJobSerializer(serializers.ModelSerializer):
    source_a_name = serializers.CharField(source="source_a.name", read_only=True)
    source_b_name = serializers.CharField(source="source_b.name", read_only=True)

    class Meta:
        model = ReconciliationJob
        fields = [
            "id",
            "name",
            "source_a",
            "source_a_name",
            "source_b",
            "source_b_name",
            "status",
            "total_compared",
            "matched_count",
            "mismatch_count",
            "missing_in_a_count",
            "missing_in_b_count",
            "duplicate_count",
            "started_at",
            "completed_at",
            "created_at",
        ]


class ReconciliationResultSerializer(serializers.ModelSerializer):
    job_name = serializers.CharField(source="job.name", read_only=True)

    class Meta:
        model = ReconciliationResult
        fields = [
            "id",
            "job",
            "job_name",
            "employee_identifier",
            "mismatch_type",
            "field_name",
            "source_a_value",
            "source_b_value",
            "severity",
            "resolution_status",
            "created_at",
        ]


class EmployeeMatchSerializer(serializers.ModelSerializer):
    source_a_name = serializers.CharField(source="source_a.name", read_only=True)
    source_b_name = serializers.CharField(source="source_b.name", read_only=True)

    class Meta:
        model = EmployeeMatch
        fields = [
            "id",
            "source_a",
            "source_a_name",
            "source_b",
            "source_b_name",
            "employee_a",
            "employee_b",
            "employee_identifier",
            "match_type",
            "confidence_score",
            "matched_fields_json",
            "review_status",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "source_a",
            "source_b",
            "employee_a",
            "employee_b",
            "employee_identifier",
            "match_type",
            "confidence_score",
            "matched_fields_json",
            "created_at",
        ]


class RunValidationScanSerializer(serializers.Serializer):
    data_source = serializers.UUIDField(required=False, allow_null=True)


class RunReconciliationSerializer(serializers.Serializer):
    source_a = serializers.UUIDField()
    source_b = serializers.UUIDField()
    name = serializers.CharField(max_length=160, required=False, default="")
    field_mapping = serializers.DictField(
        child=serializers.CharField(), required=False, default=dict
    )

    def validate(self, attrs):
        if attrs["source_a"] == attrs["source_b"]:
            raise serializers.ValidationError("source_a and source_b must be different.")
        return attrs


class ResolveIdentitiesSerializer(serializers.Serializer):
    source_a = serializers.UUIDField()
    source_b = serializers.UUIDField()
    match_fields = serializers.ListField(
        child=serializers.ChoiceField(choices=["email", "full_name", "department", "hire_date"]),
        required=False,
        default=["email", "full_name"],
    )

    def validate(self, attrs):
        if attrs["source_a"] == attrs["source_b"]:
            raise serializers.ValidationError("source_a and source_b must be different.")
        return attrs


class AIInvestigationSerializer(serializers.ModelSerializer):
    requested_by_username = serializers.CharField(
        source="requested_by.username", read_only=True, default=""
    )

    class Meta:
        model = AIInvestigation
        fields = [
            "id",
            "title",
            "target_type",
            "target_id",
            "issue_type",
            "severity",
            "confidence",
            "status",
            "model_used",
            "prompt_summary",
            "investigation_summary",
            "confirmed_facts_json",
            "possible_causes_json",
            "evidence_references_json",
            "recommended_actions_json",
            "technical_report_markdown",
            "requested_by_username",
            "created_at",
        ]


class DataDriftRecordSerializer(serializers.ModelSerializer):
    source_a_name = serializers.CharField(source="source_a.name", read_only=True)
    source_b_name = serializers.CharField(source="source_b.name", read_only=True)

    class Meta:
        model = DataDriftRecord
        fields = [
            "id",
            "source_a_name",
            "source_b_name",
            "employee_identifier",
            "affected_field",
            "mismatch_type",
            "first_detected_at",
            "last_detected_at",
            "resolved_at",
            "occurrence_count",
            "status",
            "severity",
            "latest_source_a_value",
            "latest_source_b_value",
        ]
        read_only_fields = fields


class IntegrationSLAPolicySerializer(serializers.ModelSerializer):
    data_source_name = serializers.CharField(source="data_source.name", read_only=True)

    class Meta:
        model = IntegrationSLAPolicy
        fields = [
            "id",
            "data_source",
            "data_source_name",
            "max_duration_ms",
            "max_sync_interval_hours",
            "max_failure_rate_pct",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_data_source(self, value):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            if value.organization_id != request.user.organization_id:
                raise serializers.ValidationError(
                    "DataSource does not belong to your organization."
                )
        return value
        read_only_fields = [
            "id",
            "severity",
            "confidence",
            "status",
            "model_used",
            "investigation_summary",
            "confirmed_facts_json",
            "possible_causes_json",
            "evidence_references_json",
            "recommended_actions_json",
            "technical_report_markdown",
            "requested_by_username",
            "created_at",
        ]


class DataDriftRecordSerializer(serializers.ModelSerializer):
    source_a_name = serializers.CharField(source="source_a.name", read_only=True)
    source_b_name = serializers.CharField(source="source_b.name", read_only=True)

    class Meta:
        model = DataDriftRecord
        fields = [
            "id",
            "source_a_name",
            "source_b_name",
            "employee_identifier",
            "affected_field",
            "mismatch_type",
            "first_detected_at",
            "last_detected_at",
            "resolved_at",
            "occurrence_count",
            "status",
            "severity",
            "latest_source_a_value",
            "latest_source_b_value",
        ]
        read_only_fields = fields


class IntegrationSLAPolicySerializer(serializers.ModelSerializer):
    data_source_name = serializers.CharField(source="data_source.name", read_only=True)

    class Meta:
        model = IntegrationSLAPolicy
        fields = [
            "id",
            "data_source",
            "data_source_name",
            "max_duration_ms",
            "max_sync_interval_hours",
            "max_failure_rate_pct",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_data_source(self, value):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            if value.organization_id != request.user.organization_id:
                raise serializers.ValidationError(
                    "DataSource does not belong to your organization."
                )
        return value
