from django.contrib.auth.models import AbstractUser
from django.db import models

from .base_models import TimeStampedUUIDModel


class Organization(TimeStampedUUIDModel):
    """Tenant organization for strict data isolation across the platform."""

    class PlanTier(models.TextChoices):
        STARTER = "STARTER", "Starter"
        GROWTH = "GROWTH", "Growth"
        ENTERPRISE = "ENTERPRISE", "Enterprise"

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=150, unique=True)
    industry = models.CharField(max_length=100, blank=True, default="HR Technology")
    plan_tier = models.CharField(
        max_length=20, choices=PlanTier.choices, default=PlanTier.STARTER
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        indexes = [
            models.Index(fields=["slug"]),
            models.Index(fields=["is_active"]),
        ]

    def __str__(self) -> str:
        return self.name


class User(AbstractUser, TimeStampedUUIDModel):
    """Custom user model scoped to an Organization."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        ANALYST = "ANALYST", "Data Analyst"
        VIEWER = "VIEWER", "Viewer"

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="users",
        null=True,
        blank=True,
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.ANALYST)
    job_title = models.CharField(max_length=120, blank=True, default="")

    class Meta:
        ordering = ["username"]
        indexes = [
            models.Index(fields=["organization", "role"]),
            models.Index(fields=["email"]),
        ]

    def __str__(self) -> str:
        org_name = self.organization.name if self.organization else "No Org"
        return f"{self.username} ({org_name})"
