from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.accounts.base_models import TimeStampedUUIDModel
from apps.accounts.models import Organization
from apps.employees.models import Employee
from apps.integrations.models import DataSource


class ValidationRule(TimeStampedUUIDModel):
    """Configurable data quality validation rule scoped to an organization."""

    class Category(models.TextChoices):
        COMPLETENESS = "COMPLETENESS", "Completeness"
        FORMAT = "FORMAT", "Format"
        CONSISTENCY = "CONSISTENCY", "Consistency"
        BUSINESS_RULE = "BUSINESS_RULE", "Business Rule"

    class Severity(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"
        LOW = "LOW", "Low"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="validation_rules"
    )
    rule_code = models.CharField(max_length=64)
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    category = models.CharField(
        max_length=32, choices=Category.choices, default=Category.COMPLETENESS
    )
    severity = models.CharField(
        max_length=20, choices=Severity.choices, default=Severity.HIGH
    )
    target_field = models.CharField(max_length=80)
    rule_config_json = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["rule_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "rule_code"],
                name="uniq_validation_rule_org_code",
            )
        ]
        indexes = [
            models.Index(fields=["organization", "is_active"]),
            models.Index(fields=["organization", "severity"]),
        ]

    def __str__(self) -> str:
        return f"{self.rule_code}: {self.name}"


class ValidationResult(TimeStampedUUIDModel):
    """Individual validation failure detected on an employee/assignment record."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
        RESOLVED = "RESOLVED", "Resolved"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="validation_results"
    )
    data_source = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="validation_results"
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="validation_results",
        null=True,
        blank=True,
    )
    rule = models.ForeignKey(
        ValidationRule, on_delete=models.CASCADE, related_name="results"
    )
    employee_identifier = models.CharField(max_length=120, db_index=True)
    severity = models.CharField(
        max_length=20, choices=ValidationRule.Severity.choices
    )
    error_description = models.TextField()
    field_name = models.CharField(max_length=80, blank=True, default="")
    actual_value = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN
    )
    detected_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-detected_at"]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "severity"]),
            models.Index(fields=["organization", "data_source"]),
        ]

    def __str__(self) -> str:
        return f"[{self.severity}] {self.employee_identifier} - {self.rule.rule_code}"


class ReconciliationJob(TimeStampedUUIDModel):
    """Cross-system reconciliation run comparing two connected data sources."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="reconciliation_jobs"
    )
    name = models.CharField(max_length=160)
    source_a = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="reconciliation_jobs_as_a"
    )
    source_b = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="reconciliation_jobs_as_b"
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    total_compared = models.PositiveIntegerField(default=0)
    matched_count = models.PositiveIntegerField(default=0)
    mismatch_count = models.PositiveIntegerField(default=0)
    missing_in_a_count = models.PositiveIntegerField(default=0)
    missing_in_b_count = models.PositiveIntegerField(default=0)
    duplicate_count = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reconciliation_jobs",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.source_a.name} vs {self.source_b.name})"


class ReconciliationResult(TimeStampedUUIDModel):
    """Specific discrepancy identified during a ReconciliationJob."""

    class MismatchType(models.TextChoices):
        MISSING_IN_SOURCE_A = "MISSING_IN_SOURCE_A", "Missing in Source A"
        MISSING_IN_SOURCE_B = "MISSING_IN_SOURCE_B", "Missing in Source B"
        DUPLICATE_RECORD = "DUPLICATE_RECORD", "Duplicate Record"
        FIELD_MISMATCH = "FIELD_MISMATCH", "Field Mismatch"
        STATUS_MISMATCH = "STATUS_MISMATCH", "Status Mismatch"
        SALARY_MISMATCH = "SALARY_MISMATCH", "Salary Mismatch"
        DATE_MISMATCH = "DATE_MISMATCH", "Date Mismatch"

    class ResolutionStatus(models.TextChoices):
        OPEN = "OPEN", "Open"
        INVESTIGATING = "INVESTIGATING", "Investigating"
        RESOLVED = "RESOLVED", "Resolved"
        IGNORED = "IGNORED", "Ignored"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="reconciliation_results"
    )
    job = models.ForeignKey(
        ReconciliationJob, on_delete=models.CASCADE, related_name="results"
    )
    employee_identifier = models.CharField(max_length=120, db_index=True)
    mismatch_type = models.CharField(max_length=32, choices=MismatchType.choices)
    field_name = models.CharField(max_length=80, blank=True, default="")
    source_a_value = models.CharField(max_length=255, blank=True, default="")
    source_b_value = models.CharField(max_length=255, blank=True, default="")
    severity = models.CharField(
        max_length=20,
        choices=ValidationRule.Severity.choices,
        default=ValidationRule.Severity.MEDIUM,
    )
    resolution_status = models.CharField(
        max_length=20,
        choices=ResolutionStatus.choices,
        default=ResolutionStatus.OPEN,
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "mismatch_type"]),
            models.Index(fields=["organization", "resolution_status"]),
            models.Index(fields=["job", "mismatch_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.employee_identifier} - {self.mismatch_type} ({self.field_name})"


class AIInvestigation(TimeStampedUUIDModel):
    """AI-assisted root cause investigation report (read-only analysis)."""

    class TargetType(models.TextChoices):
        VALIDATION_RESULT = "VALIDATION_RESULT", "Validation Result"
        RECONCILIATION_RESULT = "RECONCILIATION_RESULT", "Reconciliation Result"
        INTEGRATION_EXECUTION = "INTEGRATION_EXECUTION", "Integration Execution"
        GENERAL = "GENERAL", "General"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"
        AI_DISABLED = "AI_DISABLED", "AI Disabled"

    class IssueType(models.TextChoices):
        SALARY_MISMATCH = "SALARY_MISMATCH", "Salary Mismatch"
        EMPLOYMENT_STATUS_MISMATCH = "EMPLOYMENT_STATUS_MISMATCH", "Employment Status Mismatch"
        MISSING_EMPLOYEE = "MISSING_EMPLOYEE", "Missing Employee"
        DUPLICATE_EMPLOYEE = "DUPLICATE_EMPLOYEE", "Duplicate Employee"
        INVALID_EMPLOYEE_INFO = "INVALID_EMPLOYEE_INFO", "Invalid Employee Information"
        EFFECTIVE_DATE_MISMATCH = "EFFECTIVE_DATE_MISMATCH", "Effective-Date Mismatch"
        ASSIGNMENT_MISMATCH = "ASSIGNMENT_MISMATCH", "Assignment Mismatch"
        INTEGRATION_FAILURE = "INTEGRATION_FAILURE", "Integration Failure"
        GENERAL = "GENERAL", "General"

    class Confidence(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="ai_investigations"
    )
    title = models.CharField(max_length=200)
    target_type = models.CharField(
        max_length=32, choices=TargetType.choices, default=TargetType.GENERAL
    )
    target_id = models.CharField(max_length=100, blank=True, default="")
    issue_type = models.CharField(
        max_length=40, choices=IssueType.choices, default=IssueType.GENERAL
    )
    severity = models.CharField(
        max_length=20,
        choices=ValidationRule.Severity.choices,
        default=ValidationRule.Severity.MEDIUM,
    )
    confidence = models.CharField(
        max_length=10, choices=Confidence.choices, default=Confidence.MEDIUM
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    model_used = models.CharField(max_length=80, blank=True, default="")
    prompt_summary = models.TextField(blank=True, default="")
    investigation_summary = models.TextField(blank=True, default="")
    confirmed_facts_json = models.JSONField(default=list, blank=True)
    possible_causes_json = models.JSONField(default=list, blank=True)
    evidence_references_json = models.JSONField(default=list, blank=True)
    recommended_actions_json = models.JSONField(default=list, blank=True)
    technical_report_markdown = models.TextField(blank=True, default="")
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_investigations",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "target_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} [{self.status}]"


class EmployeeMatch(TimeStampedUUIDModel):
    """Cross-system identity resolution and intra-source duplicate match record."""

    class MatchType(models.TextChoices):
        EXACT_ID = "EXACT_ID", "Exact ID Match"
        FIELD_MATCH = "FIELD_MATCH", "Configurable Field Match"
        POTENTIAL_DUPLICATE = "POTENTIAL_DUPLICATE", "Potential Duplicate (Same Source)"
        MISSING_IN_A = "MISSING_IN_A", "Missing in Source A"
        MISSING_IN_B = "MISSING_IN_B", "Missing in Source B"

    class ReviewStatus(models.TextChoices):
        AUTO_MATCHED = "AUTO_MATCHED", "Auto Matched"
        PENDING_REVIEW = "PENDING_REVIEW", "Pending Review"
        CONFIRMED = "CONFIRMED", "Confirmed"
        REJECTED = "REJECTED", "Rejected"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="employee_matches"
    )
    source_a = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="matches_as_a"
    )
    source_b = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="matches_as_b"
    )
    employee_a = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="matches_as_a",
        null=True,
        blank=True,
    )
    employee_b = models.ForeignKey(
        Employee,
        on_delete=models.CASCADE,
        related_name="matches_as_b",
        null=True,
        blank=True,
    )
    employee_identifier = models.CharField(max_length=120, db_index=True)
    match_type = models.CharField(max_length=32, choices=MatchType.choices)
    confidence_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    matched_fields_json = models.JSONField(default=list, blank=True)
    review_status = models.CharField(
        max_length=20,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING_REVIEW,
    )

    class Meta:
        ordering = ["-confidence_score", "employee_identifier"]
        indexes = [
            models.Index(fields=["organization", "match_type"]),
            models.Index(fields=["organization", "review_status"]),
        ]

    def __str__(self) -> str:
        return f"{self.employee_identifier} [{self.match_type}] ({self.confidence_score}%)"


class DataDriftRecord(TimeStampedUUIDModel):
    """Historical discrepancy tracking for cross-system HR data drift."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        RECURRING = "RECURRING", "Recurring"
        RESOLVED = "RESOLVED", "Resolved"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="drift_records"
    )
    source_a = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="drift_as_a"
    )
    source_b = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="drift_as_b"
    )
    employee_identifier = models.CharField(max_length=120, db_index=True)
    affected_field = models.CharField(max_length=80, db_index=True)
    mismatch_type = models.CharField(max_length=32)
    first_detected_at = models.DateTimeField(default=timezone.now)
    last_detected_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    occurrence_count = models.PositiveIntegerField(default=1)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN
    )
    severity = models.CharField(
        max_length=20,
        choices=ValidationRule.Severity.choices,
        default=ValidationRule.Severity.MEDIUM,
    )
    latest_source_a_value = models.CharField(max_length=255, blank=True, default="")
    latest_source_b_value = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-last_detected_at"]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "organization",
                    "source_a",
                    "source_b",
                    "employee_identifier",
                    "affected_field",
                ],
                name="uniq_drift_org_sources_emp_field",
            )
        ]
        indexes = [
            models.Index(fields=["organization", "status"]),
            models.Index(fields=["organization", "severity"]),
        ]

    def __str__(self) -> str:
        return f"{self.employee_identifier}.{self.affected_field} [{self.status} x{self.occurrence_count}]"


class IntegrationSLAPolicy(TimeStampedUUIDModel):
    """Configurable SLA thresholds per connected DataSource."""

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="sla_policies"
    )
    data_source = models.OneToOneField(
        DataSource, on_delete=models.CASCADE, related_name="sla_policy"
    )
    max_duration_ms = models.PositiveIntegerField(default=30000)
    max_sync_interval_hours = models.PositiveIntegerField(default=24)
    max_failure_rate_pct = models.DecimalField(
        max_digits=5, decimal_places=2, default=5.00
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["data_source__name"]
        indexes = [
            models.Index(fields=["organization", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"SLA: {self.data_source.name} (<={self.max_duration_ms}ms)"


class DataQualitySnapshot(TimeStampedUUIDModel):
    """Point-in-time snapshot for historical data quality trend reporting."""

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="quality_snapshots"
    )
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)
    overall_score = models.FloatField(default=100.0)
    completeness = models.FloatField(default=100.0)
    validity = models.FloatField(default=100.0)
    uniqueness = models.FloatField(default=100.0)
    consistency = models.FloatField(default=100.0)
    total_employees = models.PositiveIntegerField(default=0)
    open_failures = models.PositiveIntegerField(default=0)
    open_mismatches = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["recorded_at"]
        indexes = [
            models.Index(fields=["organization", "recorded_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.organization.name} ({self.overall_score}% @ {self.recorded_at:%Y-%m-%d})"
