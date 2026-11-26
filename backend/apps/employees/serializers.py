from rest_framework import serializers

from apps.quality.models import ValidationResult

from .models import Assignment, Employee


class AssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Assignment
        fields = [
            "id",
            "external_assignment_id",
            "assignment_number",
            "assignment_status",
            "job_title",
            "department",
            "legal_employer",
            "location",
            "manager_employee_number",
            "effective_start_date",
            "effective_end_date",
            "is_primary",
        ]


class EmployeeValidationSummarySerializer(serializers.ModelSerializer):
    rule_code = serializers.CharField(source="rule.rule_code", read_only=True)
    rule_name = serializers.CharField(source="rule.name", read_only=True)

    class Meta:
        model = ValidationResult
        fields = [
            "id",
            "rule_code",
            "rule_name",
            "severity",
            "error_description",
            "field_name",
            "actual_value",
            "status",
            "detected_at",
        ]


class EmployeeListSerializer(serializers.ModelSerializer):
    data_source_name = serializers.CharField(source="data_source.name", read_only=True)
    data_source_type = serializers.CharField(
        source="data_source.source_type", read_only=True
    )
    open_validation_issues = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Employee
        fields = [
            "id",
            "data_source",
            "data_source_name",
            "data_source_type",
            "external_record_id",
            "employee_number",
            "first_name",
            "last_name",
            "full_name",
            "email",
            "employment_status",
            "department",
            "hire_date",
            "effective_date",
            "salary_amount",
            "salary_currency",
            "open_validation_issues",
            "synced_at",
        ]


class EmployeeDetailSerializer(EmployeeListSerializer):
    assignments = AssignmentSerializer(many=True, read_only=True)
    validation_results = EmployeeValidationSummarySerializer(many=True, read_only=True)

    class Meta(EmployeeListSerializer.Meta):
        fields = EmployeeListSerializer.Meta.fields + [
            "assignments",
            "validation_results",
            "created_at",
            "updated_at",
        ]
