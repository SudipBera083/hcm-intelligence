"""
Management command to generate or reset the reproducible Enterprise Synthetic HR Demo.

Usage:
  python manage.py generate_enterprise_demo --employees 20000 --seed 42
  python manage.py generate_enterprise_demo --dry-run
  python manage.py generate_enterprise_demo --reset --confirm-reset
"""

import json

from django.core.management.base import BaseCommand, CommandError

from apps.employees.services.enterprise_demo_engine import (
    DEFAULT_ORG_NAME,
    reset_enterprise_demo,
    run_enterprise_demo,
)


class Command(BaseCommand):
    help = "Generate or reset a reproducible two-source enterprise synthetic HR demo."

    def add_arguments(self, parser):
        parser.add_argument(
            "--employees",
            type=int,
            default=20000,
            help="Number of logical employees to generate (default: 20000).",
        )
        parser.add_argument(
            "--seed",
            type=int,
            default=42,
            help="Deterministic PRNG seed (default: 42).",
        )
        parser.add_argument(
            "--org-name",
            type=str,
            default=DEFAULT_ORG_NAME,
            help=f"Synthetic organization name (default: '{DEFAULT_ORG_NAME}').",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Compute source payloads and distribution without writing to the database.",
        )
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete only the synthetic demo organization (requires --confirm-reset).",
        )
        parser.add_argument(
            "--confirm-reset",
            action="store_true",
            help="Explicit confirmation required to execute --reset.",
        )

    def handle(self, *args, **options):
        if options["reset"]:
            if not options["confirm_reset"]:
                raise CommandError(
                    "Refusing to reset without --confirm-reset. "
                    "Pass both --reset and --confirm-reset to delete the synthetic demo org."
                )
            deleted = reset_enterprise_demo(options["org_name"])
            self.stdout.write(
                self.style.SUCCESS(
                    f"Reset complete: deleted {deleted} synthetic demo organization(s)."
                )
            )
            return

        if options["employees"] <= 0:
            raise CommandError("--employees must be a positive integer.")

        summary = run_enterprise_demo(
            employees=options["employees"],
            seed=options["seed"],
            org_name=options["org_name"],
            dry_run=options["dry_run"],
        )
        self.stdout.write(json.dumps(summary, indent=2, default=str))
