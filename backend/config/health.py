"""Liveness and readiness endpoints with zero sensitive configuration exposure."""

from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apps.integrations.services.task_monitoring import check_redis_health


@require_GET
def liveness_check(_request):
    """Lightweight process liveness probe (no DB or Redis traffic)."""
    return JsonResponse({"status": "ok", "service": "hcm-intelligence-backend"})


@require_GET
def readiness_check(_request):
    """Readiness probe verifying database connectivity and required broker availability."""
    db_status = "ok"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except (DatabaseError, Exception):
        db_status = "unavailable"

    redis_info = check_redis_health()
    if redis_info.get("eager_mode"):
        redis_status = "skipped_eager"
        redis_ok = True
    elif redis_info.get("available"):
        redis_status = "ok"
        redis_ok = True
    else:
        redis_status = "unavailable"
        redis_ok = False

    is_ready = db_status == "ok" and redis_ok
    overall_status = "ready" if is_ready else ("unavailable" if db_status != "ok" else "degraded")
    http_status = 200 if is_ready else 503

    return JsonResponse(
        {
            "status": overall_status,
            "service": "hcm-intelligence-backend",
            "checks": {
                "database": db_status,
                "redis": redis_status,
            },
        },
        status=http_status,
    )
