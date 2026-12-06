"""
Django settings for HCM Intelligence backend.
"""

import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

# Load environment variables from root .env if present
load_dotenv(PROJECT_ROOT / ".env")

SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "dev-only-insecure-key-replace-in-production-hcm-intelligence",
)

DEBUG = os.getenv("DJANGO_DEBUG", "True").lower() in ("true", "1", "yes")

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    # Local apps
    "apps.accounts",
    "apps.integrations",
    "apps.employees",
    "apps.quality",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


def _is_local_ci_postgres_host(host: str) -> bool:
    """Allow insecure SSL disablement only for the exact Docker CI PostgreSQL host."""
    return host.strip().lower() == "hcm-ci-pg"


def _resolve_postgres_sslmode(
    environ,
    *,
    debug: bool,
    host: str,
    explicit_sslmode: str,
) -> str:
    """Enforce SSL for production PostgreSQL while permitting explicit local/CI disablement."""
    sslmode = explicit_sslmode.strip()
    if debug:
        return sslmode
    if not sslmode:
        return "require"
    if sslmode.lower() in {"disable", "allow", "prefer"}:
        allow_ci_disable = environ.get(
            "ALLOW_INSECURE_CI_POSTGRES_SSL", "False"
        ).strip().lower() in (
            "true",
            "1",
            "yes",
        )
        if allow_ci_disable and _is_local_ci_postgres_host(host):
            return sslmode.lower()
        raise ImproperlyConfigured(
            "Production PostgreSQL (DJANGO_DEBUG=False) requires SSL; "
            f"sslmode={sslmode!r} is rejected outside explicit local Docker CI."
        )
    return sslmode


def build_database_config(env=None, *, debug: bool = True, base_dir: Path = BASE_DIR) -> dict:
    """Build Django DATABASES config supporting DATABASE_URL (Neon), POSTGRES_*, or SQLite."""
    environ = os.environ if env is None else env
    database_url = environ.get("DATABASE_URL", "").strip()
    if database_url.startswith(("postgres://", "postgresql://")):
        parsed = urlparse(database_url)
        query = parse_qs(parsed.query)
        host = parsed.hostname or "localhost"
        options: dict[str, str] = {}
        raw_sslmode = (query.get("sslmode") or [environ.get("POSTGRES_SSLMODE", "").strip()])[0]
        sslmode = _resolve_postgres_sslmode(
            environ,
            debug=debug,
            host=host,
            explicit_sslmode=raw_sslmode,
        )
        if sslmode:
            options["sslmode"] = sslmode
        if "channel_binding" in query and query["channel_binding"]:
            options["channel_binding"] = query["channel_binding"][0]
        db_cfg: dict = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed.path.lstrip("/")) or "hcm_intelligence",
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": host,
            "PORT": str(parsed.port or 5432),
            "CONN_MAX_AGE": int(environ.get("DB_CONN_MAX_AGE", "60")),
            "CONN_HEALTH_CHECKS": True,
        }
        if options:
            db_cfg["OPTIONS"] = options
        return {"default": db_cfg}

    db_engine = environ.get("DB_ENGINE", "sqlite").lower()
    if db_engine == "postgresql":
        host = environ.get("POSTGRES_HOST", "localhost")
        sslmode = _resolve_postgres_sslmode(
            environ,
            debug=debug,
            host=host,
            explicit_sslmode=environ.get("POSTGRES_SSLMODE", ""),
        )
        db_cfg = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": environ.get("POSTGRES_DB", "hcm_intelligence"),
            "USER": environ.get("POSTGRES_USER", "hcm_user"),
            "PASSWORD": environ.get("POSTGRES_PASSWORD", ""),
            "HOST": host,
            "PORT": environ.get("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": int(environ.get("DB_CONN_MAX_AGE", "60")),
            "CONN_HEALTH_CHECKS": True,
        }
        if sslmode:
            db_cfg["OPTIONS"] = {"sslmode": sslmode}
        return {"default": db_cfg}

    _sqlite_path = environ.get("SQLITE_DB_PATH", "").strip()
    return {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": Path(_sqlite_path) if _sqlite_path else base_dir / "db.sqlite3",
        }
    }


DATABASES = build_database_config(debug=DEBUG, base_dir=BASE_DIR)
DB_ENGINE = (
    "postgresql" if DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql" else "sqlite"
)

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# CORS
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

# Django REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.getenv("DRF_THROTTLE_ANON", "100/minute"),
        "user": os.getenv("DRF_THROTTLE_USER", "1000/minute"),
    },
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

JWT_ACCESS_TOKEN_MINUTES = max(5, int(os.getenv("JWT_ACCESS_TOKEN_MINUTES", "30")))
JWT_REFRESH_TOKEN_DAYS = max(1, int(os.getenv("JWT_REFRESH_TOKEN_DAYS", "7")))

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=JWT_ACCESS_TOKEN_MINUTES),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=JWT_REFRESH_TOKEN_DAYS),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}


def build_cache_config(env=None):
    """Use shared RedisCache when configured; fall back to LocMemCache for isolated tests/dev."""
    environ = os.environ if env is None else env
    explicit_redis = (environ.get("REDIS_CACHE_URL") or environ.get("REDIS_URL") or "").strip()
    broker_url = environ.get("CELERY_BROKER_URL", "").strip()
    eager = environ.get("CELERY_TASK_ALWAYS_EAGER", "True").strip().lower() in (
        "true",
        "1",
        "yes",
    )
    redis_url = explicit_redis or (
        broker_url if not eager and broker_url.startswith(("redis://", "rediss://")) else ""
    )
    if redis_url.startswith(("redis://", "rediss://")):
        return {
            "default": {
                "BACKEND": "django.core.cache.backends.redis.RedisCache",
                "LOCATION": redis_url,
            }
        }
    return {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "hcm-intelligence-local",
        }
    }


CACHES = build_cache_config()

SPECTACULAR_SETTINGS = {
    "TITLE": "HCM Intelligence API",
    "DESCRIPTION": (
        "Enterprise HR Data Quality, Cross-System Reconciliation, and "
        "Integration Intelligence Platform API."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Optional Gemini AI Service Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

# Celery & Redis Background Processing Configuration
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")
CELERY_TASK_ALWAYS_EAGER = os.getenv("CELERY_TASK_ALWAYS_EAGER", "True").lower() in (
    "true",
    "1",
    "yes",
)
CELERY_TASK_EAGER_PROPAGATES = False
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = False
CELERY_TASK_DEFAULT_RETRY_DELAY = 5
CELERY_TASK_MAX_RETRIES = 3
CELERY_BEAT_ENABLED = os.getenv(
    "CELERY_BEAT_ENABLED",
    "False" if CELERY_TASK_ALWAYS_EAGER else "True",
).lower() in ("true", "1", "yes")
CELERY_BEAT_SCHEDULE = (
    {
        "dispatch-due-sync-schedules": {
            "task": "apps.integrations.tasks.task_dispatch_due_schedules",
            "schedule": int(os.getenv("CELERY_BEAT_POLL_SECONDS", "60")),
        },
    }
    if CELERY_BEAT_ENABLED
    else {}
)
TASK_STALE_RUNNING_SECONDS = int(os.getenv("TASK_STALE_RUNNING_SECONDS", "1800"))

# Production Security Hardening (active only when DEBUG=False)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
CSRF_TRUSTED_ORIGINS = [
    origin.strip() for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if origin.strip()
]

INSECURE_SECRET_KEYS = {
    "",
    "dev-only-insecure-key-replace-in-production-hcm-intelligence",
    "change-me-to-a-long-random-secret-key",
    "secret",
}


def validate_production_settings(
    *,
    debug: bool,
    secret_key: str,
    allowed_hosts: list[str],
    db_engine: str,
    postgres_password: str,
) -> None:
    """Fail fast on insecure or incomplete configuration when DEBUG=False."""
    if debug:
        return
    if secret_key in INSECURE_SECRET_KEYS or len(secret_key.strip()) < 32:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY must be set to a strong >=32-character secret when DJANGO_DEBUG=False."
        )
    if not allowed_hosts or "*" in allowed_hosts:
        raise ImproperlyConfigured(
            "DJANGO_ALLOWED_HOSTS must list explicit hostnames (not empty or '*') when DJANGO_DEBUG=False."
        )
    if db_engine != "postgresql":
        raise ImproperlyConfigured(
            "SQLite is not allowed when DJANGO_DEBUG=False; configure DATABASE_URL or DB_ENGINE=postgresql."
        )
    if not postgres_password.strip() or postgres_password.strip() == "change-me":
        raise ImproperlyConfigured(
            "POSTGRES_PASSWORD must be configured with a non-placeholder value when DB_ENGINE=postgresql and DJANGO_DEBUG=False."
        )


if not DEBUG:
    validate_production_settings(
        debug=DEBUG,
        secret_key=SECRET_KEY,
        allowed_hosts=ALLOWED_HOSTS,
        db_engine=DB_ENGINE,
        postgres_password=DATABASES["default"].get("PASSWORD", ""),
    )
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "True").lower() in ("true", "1")
    SECURE_REDIRECT_EXEMPT = [r"^api/health/"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
