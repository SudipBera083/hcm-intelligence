"""Redis broker and Celery worker health inspection."""

from typing import Any

import redis
from celery import current_app
from django.conf import settings
from django.core.cache import cache

WORKER_HEALTH_CACHE_KEY = "hcm:monitoring:celery_workers"
WORKER_HEALTH_CACHE_TTL_SECONDS = 10


def check_redis_health() -> dict[str, Any]:
    """Check whether Redis broker is reachable without exposing URL credentials."""
    broker_url = getattr(settings, "CELERY_BROKER_URL", "")
    eager = bool(getattr(settings, "CELERY_TASK_ALWAYS_EAGER", True))
    if eager:
        return {
            "available": False,
            "eager_mode": True,
            "error": "",
        }
    if not broker_url:
        return {
            "available": False,
            "eager_mode": eager,
            "error": "CELERY_BROKER_URL is not configured.",
        }
    try:
        client = redis.Redis.from_url(broker_url, socket_connect_timeout=0.3, socket_timeout=0.3)
        client.ping()
        return {"available": True, "eager_mode": eager, "error": ""}
    except Exception as exc:
        return {
            "available": False,
            "eager_mode": eager,
            "error": (
                f"Redis unavailable ({exc.__class__.__name__}). "
                "Set CELERY_TASK_ALWAYS_EAGER=True for local eager execution."
            ),
        }


def check_celery_workers_health(timeout: float = 0.5) -> dict[str, Any]:
    """
    Inspect live Celery workers with short timeout and brief caching.
    Never claims distributed workers are verified in eager mode or when Redis is offline.
    """
    eager = bool(getattr(settings, "CELERY_TASK_ALWAYS_EAGER", True))
    if eager:
        return {
            "available": False,
            "active_workers": 0,
            "eager_mode": True,
            "verified": False,
            "note": "Eager mode enabled; distributed workers are not verified.",
        }

    cached = cache.get(WORKER_HEALTH_CACHE_KEY)
    if cached is not None:
        return cached

    redis_health = check_redis_health()
    if not redis_health.get("available"):
        result = {
            "available": False,
            "active_workers": 0,
            "eager_mode": False,
            "verified": False,
            "note": "Redis broker unavailable; worker inspection skipped.",
        }
        cache.set(WORKER_HEALTH_CACHE_KEY, result, WORKER_HEALTH_CACHE_TTL_SECONDS)
        return result

    try:
        responses = current_app.control.inspect(timeout=timeout).ping() or {}
        active_count = len(responses)
        result = {
            "available": active_count > 0,
            "active_workers": active_count,
            "eager_mode": False,
            "verified": True,
            "note": "" if active_count > 0 else "No active Celery workers responded to ping.",
        }
    except Exception as exc:
        result = {
            "available": False,
            "active_workers": 0,
            "eager_mode": False,
            "verified": False,
            "note": f"Worker inspection failed ({exc.__class__.__name__}).",
        }

    cache.set(WORKER_HEALTH_CACHE_KEY, result, WORKER_HEALTH_CACHE_TTL_SECONDS)
    return result
