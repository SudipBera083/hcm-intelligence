from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.settings import build_database_config, validate_production_settings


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

    def test_rejects_sqlite_in_production(self):
        with self.assertRaises(ImproperlyConfigured):
            validate_production_settings(
                debug=False,
                secret_key="x" * 48,
                allowed_hosts=["hcm.example.com"],
                db_engine="sqlite",
                postgres_password="",
            )

    def test_build_database_config_parses_neon_database_url_with_ssl(self):
        cfg = build_database_config(
            {
                "DATABASE_URL": "postgresql://neon_user:secret_pw@ep-cool-host.us-east-2.aws.neon.tech:5432/neondb?sslmode=require&channel_binding=require"
            },
            debug=False,
            base_dir=Path("/tmp"),
        )["default"]
        self.assertEqual(cfg["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(cfg["NAME"], "neondb")
        self.assertEqual(cfg["USER"], "neon_user")
        self.assertEqual(cfg["PASSWORD"], "secret_pw")
        self.assertEqual(cfg["HOST"], "ep-cool-host.us-east-2.aws.neon.tech")
        self.assertEqual(cfg["PORT"], "5432")
        self.assertEqual(cfg["CONN_MAX_AGE"], 60)
        self.assertTrue(cfg["CONN_HEALTH_CHECKS"])
        self.assertEqual(
            cfg["OPTIONS"],
            {"sslmode": "require", "channel_binding": "require"},
        )

    def test_build_database_config_enforces_sslmode_require_when_debug_false(self):
        cfg = build_database_config(
            {
                "DB_ENGINE": "postgresql",
                "POSTGRES_DB": "hcm",
                "POSTGRES_USER": "hcm_user",
                "POSTGRES_PASSWORD": "strong-password",
                "POSTGRES_HOST": "pg.internal",
            },
            debug=False,
            base_dir=Path("/tmp"),
        )["default"]
        self.assertEqual(cfg["OPTIONS"], {"sslmode": "require"})
        self.assertTrue(cfg["CONN_HEALTH_CHECKS"])

    def test_build_database_config_enforces_sslmode_require_when_sslmode_empty_in_prod(self):
        cfg = build_database_config(
            {
                "DB_ENGINE": "postgresql",
                "POSTGRES_DB": "hcm",
                "POSTGRES_USER": "hcm_user",
                "POSTGRES_PASSWORD": "strong-password",
                "POSTGRES_HOST": "pg.internal",
                "POSTGRES_SSLMODE": "",
            },
            debug=False,
            base_dir=Path("/tmp"),
        )["default"]
        self.assertEqual(cfg["OPTIONS"], {"sslmode": "require"})

    def test_build_database_config_allows_explicit_sslmode_disable_for_local_ci(self):
        cfg = build_database_config(
            {
                "DB_ENGINE": "postgresql",
                "POSTGRES_DB": "hcm",
                "POSTGRES_USER": "hcm_user",
                "POSTGRES_PASSWORD": "strong-password",
                "POSTGRES_HOST": "hcm-ci-pg",
                "POSTGRES_SSLMODE": "disable",
                "ALLOW_INSECURE_CI_POSTGRES_SSL": "true",
            },
            debug=False,
            base_dir=Path("/tmp"),
        )["default"]
        self.assertEqual(cfg["OPTIONS"], {"sslmode": "disable"})

        url_cfg = build_database_config(
            {
                "DATABASE_URL": "postgresql://hcm_user:strong-password@hcm-ci-pg:5432/hcm?sslmode=disable",
                "ALLOW_INSECURE_CI_POSTGRES_SSL": "true",
            },
            debug=False,
            base_dir=Path("/tmp"),
        )["default"]
        self.assertEqual(url_cfg["OPTIONS"], {"sslmode": "disable"})

    def test_production_rejects_explicit_ssl_disablement(self):
        with self.assertRaises(ImproperlyConfigured):
            build_database_config(
                {
                    "DB_ENGINE": "postgresql",
                    "POSTGRES_DB": "hcm",
                    "POSTGRES_USER": "hcm_user",
                    "POSTGRES_PASSWORD": "strong-password",
                    "POSTGRES_HOST": "hcm-ci-pg",
                    "POSTGRES_SSLMODE": "disable",
                },
                debug=False,
                base_dir=Path("/tmp"),
            )

        for rejected_host in ("ep-cool-host.us-east-2.aws.neon.tech", "production-db"):
            with self.assertRaises(ImproperlyConfigured):
                build_database_config(
                    {
                        "DB_ENGINE": "postgresql",
                        "POSTGRES_DB": "hcm",
                        "POSTGRES_USER": "hcm_user",
                        "POSTGRES_PASSWORD": "strong-password",
                        "POSTGRES_HOST": rejected_host,
                        "POSTGRES_SSLMODE": "disable",
                        "ALLOW_INSECURE_CI_POSTGRES_SSL": "true",
                    },
                    debug=False,
                    base_dir=Path("/tmp"),
                )

    def test_database_url_cannot_silently_override_production_ssl_enforcement(self):
        for bad_url in (
            "postgresql://neon_user:secret_pw@ep-cool-host.us-east-2.aws.neon.tech:5432/neondb?sslmode=disable",
            "postgresql://neon_user:secret_pw@ep-cool-host.us-east-2.aws.neon.tech:5432/neondb?sslmode=prefer",
        ):
            with self.assertRaises(ImproperlyConfigured):
                build_database_config(
                    {"DATABASE_URL": bad_url, "ALLOW_INSECURE_CI_POSTGRES_SSL": "true"},
                    debug=False,
                    base_dir=Path("/tmp"),
                )

    def test_build_database_config_no_implicit_ssl_downgrade_for_database_url_in_prod(self):
        cfg = build_database_config(
            {
                "DATABASE_URL": "postgresql://neon_user:secret_pw@ep-cool-host.us-east-2.aws.neon.tech:5432/neondb"
            },
            debug=False,
            base_dir=Path("/tmp"),
        )["default"]
        self.assertEqual(cfg["OPTIONS"], {"sslmode": "require"})

    def test_build_database_config_defaults_to_sqlite_in_dev(self):
        cfg = build_database_config({}, debug=True, base_dir=Path("/app"))["default"]
        self.assertEqual(cfg["ENGINE"], "django.db.backends.sqlite3")
        self.assertEqual(cfg["NAME"], Path("/app/db.sqlite3"))

    def test_static_root_and_whitenoise_configuration(self):
        self.assertIsNotNone(settings.STATIC_ROOT)
        static_root = Path(settings.STATIC_ROOT)
        self.assertTrue(static_root.is_absolute())
        self.assertEqual(static_root, settings.BASE_DIR / "staticfiles")
        self.assertEqual(settings.STATIC_URL, "/static/")
        self.assertEqual(
            settings.STORAGES["staticfiles"]["BACKEND"],
            "whitenoise.storage.CompressedStaticFilesStorage",
        )
        sec_idx = settings.MIDDLEWARE.index("django.middleware.security.SecurityMiddleware")
        self.assertEqual(
            settings.MIDDLEWARE[sec_idx + 1],
            "whitenoise.middleware.WhiteNoiseMiddleware",
        )
