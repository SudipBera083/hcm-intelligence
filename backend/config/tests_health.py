from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase, override_settings


class HealthAndReadinessTests(TestCase):
    def test_liveness_endpoints_allow_anonymous_and_return_ok(self):
        for url in ("/api/health/", "/api/health/live/"):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(
                res.json(),
                {"status": "ok", "service": "hcm-intelligence-backend"},
            )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_readiness_succeeds_in_eager_mode(self):
        res = self.client.get("/api/health/ready/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.json(),
            {
                "status": "ready",
                "service": "hcm-intelligence-backend",
                "checks": {"database": "ok", "redis": "skipped_eager"},
            },
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch(
        "config.health.check_redis_health",
        return_value={"available": True, "eager_mode": False, "error": ""},
    )
    def test_readiness_succeeds_when_db_and_redis_available(self, _mock_redis):
        res = self.client.get("/api/health/ready/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.json()["checks"],
            {"database": "ok", "redis": "ok"},
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch(
        "config.health.check_redis_health",
        return_value={"available": False, "eager_mode": False, "error": "Redis down"},
    )
    def test_readiness_returns_503_degraded_when_redis_unavailable(self, _mock_redis):
        res = self.client.get("/api/health/ready/")
        self.assertEqual(res.status_code, 503)
        body = res.json()
        self.assertEqual(body["status"], "degraded")
        self.assertEqual(body["checks"], {"database": "ok", "redis": "unavailable"})
        self.assertNotIn("redis://", res.content.decode())

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    @patch("config.health.connection.cursor", side_effect=DatabaseError("secret-db-host"))
    def test_readiness_returns_503_unavailable_when_db_down_without_leaking_details(
        self, _mock_cursor
    ):
        res = self.client.get("/api/health/ready/")
        self.assertEqual(res.status_code, 503)
        body = res.json()
        self.assertEqual(body["status"], "unavailable")
        self.assertEqual(body["checks"]["database"], "unavailable")
        self.assertNotIn("secret-db-host", res.content.decode())
