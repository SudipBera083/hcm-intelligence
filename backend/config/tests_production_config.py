from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.settings import validate_production_settings


class ProductionConfigValidationTests(SimpleTestCase):
    def test_allows_dev_defaults_when_debug_true(self):
        validate_production_settings(
            debug=True,
            secret_key="dev-only-insecure-key-replace-in-production-hcm-intelligence",
            allowed_hosts=["localhost"],
            db_engine="sqlite",
            postgres_password="",
        )

    def test_rejects_weak_or_placeholder_secret_key_in_production(self):
        for bad_key in (
            "",
            "short",
            "dev-only-insecure-key-replace-in-production-hcm-intelligence",
            "change-me-to-a-long-random-secret-key",
        ):
            with self.assertRaises(ImproperlyConfigured):
                validate_production_settings(
                    debug=False,
                    secret_key=bad_key,
                    allowed_hosts=["app.example.com"],
                    db_engine="sqlite",
                    postgres_password="",
                )

    def test_rejects_empty_or_wildcard_allowed_hosts_in_production(self):
        for bad_hosts in ([], ["*"]):
            with self.assertRaises(ImproperlyConfigured):
                validate_production_settings(
                    debug=False,
                    secret_key="a" * 40,
                    allowed_hosts=bad_hosts,
                    db_engine="sqlite",
                    postgres_password="",
                )

    def test_rejects_missing_or_placeholder_postgres_password_in_production(self):
        for bad_pw in ("", "change-me"):
            with self.assertRaises(ImproperlyConfigured):
                validate_production_settings(
                    debug=False,
                    secret_key="a" * 40,
                    allowed_hosts=["app.example.com"],
                    db_engine="postgresql",
                    postgres_password=bad_pw,
                )

    def test_accepts_valid_production_configuration(self):
        validate_production_settings(
            debug=False,
            secret_key="x" * 48,
            allowed_hosts=["hcm.example.com"],
            db_engine="postgresql",
            postgres_password="strong-random-db-password",
        )
