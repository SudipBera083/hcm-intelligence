from django.db import models

from apps.accounts.base_models import TimeStampedUUIDModel
from apps.accounts.models import Organization
from apps.integrations.models import DataSource


class Employee(TimeStampedUUIDModel):
    """Normalized employee record ingested from a connected HR data source."""

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="employees"
    )
    data_source = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="employees"
    )
    external_record_id = models.CharField(max_length=120)
    # Intentionally nullable/blankable to allow capturing & flagging invalid source records
    employee_number = models.CharField(max_length=100, blank=True, default="", db_index=True)
    first_name = models.CharField(max_length=120, blank=True, default="")
    last_name = models.CharField(max_length=120, blank=True, default="")
    full_name = models.CharField(max_length=240, blank=True, default="")
    email = models.CharField(max_length=254, blank=True, default="")
    employment_status = models.CharField(max_length=60, blank=True, default="")
    hire_date = models.DateField(null=True, blank=True)
    effective_date = models.DateField(null=True, blank=True)
    department = models.CharField(max_length=150, blank=True, default="")
    salary_amount = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )
    salary_currency = models.CharField(max_length=10, blank=True, default="USD")
    raw_payload_json = models.JSONField(default=dict, blank=True)
    synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["employee_number", "full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "data_source", "external_record_id"],
                name="uniq_employee_org_source_ext_id",
            )
        ]
        indexes = [
            models.Index(fields=["organization", "data_source"]),
            models.Index(fields=["organization", "employee_number"]),
            models.Index(fields=["organization", "employment_status"]),
            models.Index(fields=["organization", "department"]),
        ]

    def __str__(self) -> str:
        ident = self.employee_number or self.external_record_id
        name = self.full_name or f"{self.first_name} {self.last_name}".strip() or "Unnamed"
        return f"{ident} - {name}"


class Assignment(TimeStampedUUIDModel):
    """Employee assignment / position record from a connected HR data source."""

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="assignments"
    )
    employee = models.ForeignKey(
        Employee, on_delete=models.CASCADE, related_name="assignments"
    )
    data_source = models.ForeignKey(
        DataSource, on_delete=models.CASCADE, related_name="assignments"
    )
    external_assignment_id = models.CharField(max_length=120)
    assignment_number = models.CharField(max_length=100, blank=True, default="")
    assignment_status = models.CharField(max_length=60, blank=True, default="")
    job_title = models.CharField(max_length=150, blank=True, default="")
    department = models.CharField(max_length=150, blank=True, default="")
    legal_employer = models.CharField(max_length=150, blank=True, default="")
    location = models.CharField(max_length=150, blank=True, default="")
    manager_employee_number = models.CharField(max_length=100, blank=True, default="")
    effective_start_date = models.DateField(null=True, blank=True)
    effective_end_date = models.DateField(null=True, blank=True)
    is_primary = models.BooleanField(default=True)

    class Meta:
        ordering = ["-is_primary", "assignment_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "data_source", "external_assignment_id"],
                name="uniq_assignment_org_source_ext_id",
            )
        ]
        indexes = [
            models.Index(fields=["organization", "employee"]),
            models.Index(fields=["organization", "assignment_status"]),
        ]

    def __str__(self) -> str:
        return f"{self.assignment_number or self.external_assignment_id} ({self.assignment_status})"
