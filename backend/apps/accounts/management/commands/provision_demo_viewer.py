import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Organization, User

TARGET_ORG_SLUG = "northstar-global-enterprises"
VIEWER_USERNAME = "northstar_demo_viewer"
VIEWER_EMAIL = "viewer@northstar-global-enterprises.example.test"
MIN_PASSWORD_LENGTH = 12


class Command(BaseCommand):
    help = (
        "Idempotently provision the least-privilege VIEWER demo account for "
        "Northstar Global Enterprises without modifying existing admin accounts."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--rotate-password",
            action="store_true",
            help="Update the existing viewer user's password from DEMO_VIEWER_PASSWORD.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        org = Organization.objects.filter(slug=TARGET_ORG_SLUG).first()
        if org is None:
            raise CommandError(
                f"Target organization '{TARGET_ORG_SLUG}' does not exist. "
                "Provision the Northstar demo organization before creating the viewer account."
            )

        password = os.getenv("DEMO_VIEWER_PASSWORD", "").strip()
        if len(password) < MIN_PASSWORD_LENGTH:
            raise CommandError(
                f"DEMO_VIEWER_PASSWORD must be set to a strong password (>= {MIN_PASSWORD_LENGTH} characters)."
            )

        user, created = User.objects.get_or_create(
            username=VIEWER_USERNAME,
            defaults={
                "email": VIEWER_EMAIL,
                "first_name": "Northstar",
                "last_name": "Viewer",
                "organization": org,
                "role": User.Role.VIEWER,
                "job_title": "Demo Viewer",
                "is_staff": False,
                "is_superuser": False,
                "is_active": True,
            },
        )

        if created:
            user.set_password(password)
            user.save()
            self.stdout.write(
                f"Created least-privilege VIEWER account '{VIEWER_USERNAME}' for '{org.name}'."
            )
            return

        updated_fields: list[str] = []
        if user.organization_id != org.id:
            user.organization = org
            updated_fields.append("organization")
        if user.role != User.Role.VIEWER:
            user.role = User.Role.VIEWER
            updated_fields.append("role")
        if user.is_staff:
            user.is_staff = False
            updated_fields.append("is_staff")
        if user.is_superuser:
            user.is_superuser = False
            updated_fields.append("is_superuser")
        if not user.is_active:
            user.is_active = True
            updated_fields.append("is_active")

        if options.get("rotate_password") or not user.has_usable_password():
            user.set_password(password)
            updated_fields.append("password")

        if updated_fields:
            user.save(update_fields=updated_fields)
            self.stdout.write(
                f"Updated least-privilege VIEWER account '{VIEWER_USERNAME}' ({', '.join(updated_fields)})."
            )
        else:
            self.stdout.write(
                f"VIEWER account '{VIEWER_USERNAME}' already exists and is up to date."
            )
