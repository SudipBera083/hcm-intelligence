import os
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import Organization, User
from apps.integrations.models import (
    DataSource,
    IntegrationExecution,
    WebhookDelivery,
    WebhookEndpoint,
)
from apps.quality.models import (
    AIInvestigation,
    EmployeeMatch,
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)
from config.settings import build_cache_config


class MultiTenancyAndRBACSecurityTests(APITestCase):
    def setUp(self):
        self.org_a = Organization.objects.create(name="Org Alpha", slug="org-alpha-sec")
        self.org_b = Organization.objects.create(name="Org Beta", slug="org-beta-sec")

        self.admin_a = User.objects.create_user(
            username="admin_a_sec",
            email="admin_a@example.test",
            password="Password123!",
            organization=self.org_a,
            role=User.Role.ADMIN,
        )
        self.analyst_a = User.objects.create_user(
            username="analyst_a_sec",
            email="analyst_a@example.test",
            password="Password123!",
            organization=self.org_a,
            role=User.Role.ANALYST,
        )
        self.viewer_a = User.objects.create_user(
            username="viewer_a_sec",
            email="viewer_a@example.test",
            password="Password123!",
            organization=self.org_a,
            role=User.Role.VIEWER,
        )
        self.admin_b = User.objects.create_user(
            username="admin_b_sec",
            email="admin_b@example.test",
            password="Password123!",
            organization=self.org_b,
            role=User.Role.ADMIN,
        )

        self.ds_a = DataSource.objects.create(
            organization=self.org_a,
            name="Alpha Mock",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_b = DataSource.objects.create(
            organization=self.org_b,
            name="Beta Mock",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )

    def test_unauthenticated_access_rejected(self):
        res = self.client.get(reverse("datasource-list"))
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

        res_post = self.client.post(
            reverse("datasource-list"),
            {"name": "Anon Source", "source_type": "MOCK_HRIS"},
            format="json",
        )
        self.assertEqual(res_post.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_viewer_can_read_but_cannot_mutate_data_sources_or_rules(self):
        self.client.force_authenticate(user=self.viewer_a)

        res_get = self.client.get(reverse("datasource-list"))
        self.assertEqual(res_get.status_code, status.HTTP_200_OK)

        res_post = self.client.post(
            reverse("datasource-list"),
            {"name": "Blocked Source", "source_type": "MOCK_HRIS"},
            format="json",
        )
        self.assertEqual(res_post.status_code, status.HTTP_403_FORBIDDEN)

        res_del = self.client.delete(reverse("datasource-detail", args=[self.ds_a.id]))
        self.assertEqual(res_del.status_code, status.HTTP_403_FORBIDDEN)

    def test_cross_organization_object_access_returns_404(self):
        self.client.force_authenticate(user=self.admin_a)

        res_detail = self.client.get(reverse("datasource-detail", args=[self.ds_b.id]))
        self.assertEqual(res_detail.status_code, status.HTTP_404_NOT_FOUND)

        res_patch = self.client.patch(
            reverse("datasource-detail", args=[self.ds_b.id]),
            {"name": "Hijacked"},
            format="json",
        )
        self.assertEqual(res_patch.status_code, status.HTTP_404_NOT_FOUND)

    def test_analyst_cannot_create_webhook_requiring_org_admin(self):
        self.client.force_authenticate(user=self.analyst_a)

        res_get = self.client.get(reverse("webhook-list"))
        self.assertEqual(res_get.status_code, status.HTTP_200_OK)

        res_post = self.client.post(
            reverse("webhook-list"),
            {"name": "Analyst Hook", "url": "https://hooks.example.com/a"},
            format="json",
        )
        self.assertEqual(res_post.status_code, status.HTTP_403_FORBIDDEN)


class CacheThrottlingAndJWTSecurityTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.org = Organization.objects.create(name="JWT Org", slug="jwt-sec-org")
        self.user = User.objects.create_user(
            username="jwt_sec_user",
            email="jwt@example.test",
            password="Password123!",
            organization=self.org,
            role=User.Role.ADMIN,
        )

    def test_build_cache_config_selects_redis_when_configured_and_locmem_otherwise(self):
        redis_cfg = build_cache_config({"REDIS_CACHE_URL": "redis://redis.internal:6379/1"})
        self.assertEqual(
            redis_cfg["default"]["BACKEND"],
            "django.core.cache.backends.redis.RedisCache",
        )
        self.assertEqual(redis_cfg["default"]["LOCATION"], "redis://redis.internal:6379/1")

        broker_cfg = build_cache_config(
            {
                "CELERY_TASK_ALWAYS_EAGER": "False",
                "CELERY_BROKER_URL": "redis://127.0.0.1:6379/0",
            }
        )
        self.assertEqual(
            broker_cfg["default"]["BACKEND"],
            "django.core.cache.backends.redis.RedisCache",
        )

        local_cfg = build_cache_config({"CELERY_TASK_ALWAYS_EAGER": "True"})
        self.assertEqual(
            local_cfg["default"]["BACKEND"],
            "django.core.cache.backends.locmem.LocMemCache",
        )

    def test_drf_throttling_enforces_configured_rate_using_cache(self):
        from rest_framework.throttling import AnonRateThrottle

        with patch.dict(AnonRateThrottle.THROTTLE_RATES, {"anon": "2/minute"}):
            res1 = self.client.post(reverse("token_obtain_pair"), {}, format="json")
            res2 = self.client.post(reverse("token_obtain_pair"), {}, format="json")
            res3 = self.client.post(reverse("token_obtain_pair"), {}, format="json")
        self.assertEqual(res1.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res3.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_jwt_lifetime_rotation_blacklist_and_logout_behavior(self):
        self.assertEqual(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"], timedelta(minutes=30))
        self.assertTrue(settings.SIMPLE_JWT["ROTATE_REFRESH_TOKENS"])
        self.assertTrue(settings.SIMPLE_JWT["BLACKLIST_AFTER_ROTATION"])

        login_res = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "jwt_sec_user", "password": "Password123!"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        access_token = login_res.data["access"]
        refresh_token = login_res.data["refresh"]

        # Valid access token succeeds
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        me_res = self.client.get(reverse("auth_me"))
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)

        # Expired access token fails
        expired_access = AccessToken.for_user(self.user)
        expired_access.set_exp(lifetime=timedelta(seconds=-5))
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {str(expired_access)}")
        self.assertEqual(
            self.client.get(reverse("auth_me")).status_code, status.HTTP_401_UNAUTHORIZED
        )

        # Refresh rotates token and blacklists prior refresh token
        self.client.credentials()
        refresh_res = self.client.post(
            reverse("token_refresh"),
            {"refresh": refresh_token},
            format="json",
        )
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        rotated_access = refresh_res.data["access"]
        rotated_refresh = refresh_res.data["refresh"]
        self.assertNotEqual(rotated_refresh, refresh_token)

        # Reusing old refresh token fails (blacklisted)
        reuse_res = self.client.post(
            reverse("token_refresh"),
            {"refresh": refresh_token},
            format="json",
        )
        self.assertEqual(reuse_res.status_code, status.HTTP_401_UNAUTHORIZED)

        # Invalid refresh token fails without leaking token string
        bad_refresh_str = "not-a-valid-refresh-secret"
        invalid_res = self.client.post(
            reverse("token_refresh"),
            {"refresh": bad_refresh_str},
            format="json",
        )
        self.assertEqual(invalid_res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn(bad_refresh_str, str(invalid_res.data))

        # Logout blacklists the rotated refresh token
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {rotated_access}")
        logout_res = self.client.post(
            reverse("auth_logout"),
            {"refresh": rotated_refresh},
            format="json",
        )
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

        post_logout_refresh = self.client.post(
            reverse("token_refresh"),
            {"refresh": rotated_refresh},
            format="json",
        )
        self.assertEqual(post_logout_refresh.status_code, status.HTTP_401_UNAUTHORIZED)

        # Logout with missing/invalid refresh returns 400 safely
        self.assertEqual(
            self.client.post(reverse("auth_logout"), {}, format="json").status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        bad_logout = self.client.post(
            reverse("auth_logout"),
            {"refresh": "invalid-secret-token"},
            format="json",
        )
        self.assertEqual(bad_logout.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn("invalid-secret-token", str(bad_logout.data))


class ViewerLeastPrivilegeRBACTests(APITestCase):
    def setUp(self):
        self.org_a = Organization.objects.create(
            name="Northstar Global Enterprises",
            slug="northstar-global-enterprises",
        )
        self.org_b = Organization.objects.create(
            name="Other Tenant Corp",
            slug="other-tenant-corp",
        )
        self.admin_a = User.objects.create_user(
            username="demo_northstar_global_enterpr",
            email="admin@northstar.example.test",
            password="AdminPassword123!",
            organization=self.org_a,
            role=User.Role.ADMIN,
        )
        self.analyst_a = User.objects.create_user(
            username="northstar_analyst",
            email="analyst@northstar.example.test",
            password="AnalystPassword123!",
            organization=self.org_a,
            role=User.Role.ANALYST,
        )
        self.viewer_a = User.objects.create_user(
            username="northstar_demo_viewer",
            email="viewer@northstar.example.test",
            password="ViewerPassword123!",
            organization=self.org_a,
            role=User.Role.VIEWER,
        )
        self.ds_a1 = DataSource.objects.create(
            organization=self.org_a,
            name="Oracle Mock A",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_a2 = DataSource.objects.create(
            organization=self.org_a,
            name="HRIS Mock A2",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_b = DataSource.objects.create(
            organization=self.org_b,
            name="Tenant B Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.rule_a = ValidationRule.objects.create(
            organization=self.org_a,
            rule_code="VAL_REQ_EMAIL",
            name="Require Email",
            category=ValidationRule.Category.COMPLETENESS,
            severity=ValidationRule.Severity.HIGH,
            target_field="email",
        )
        self.val_res_a = ValidationResult.objects.create(
            organization=self.org_a,
            rule=self.rule_a,
            data_source=self.ds_a1,
            employee_identifier="EMP-1",
            field_name="email",
            error_description="Missing email",
            severity=ValidationRule.Severity.HIGH,
        )
        self.recon_job_a = ReconciliationJob.objects.create(
            organization=self.org_a,
            name="Recon A",
            source_a=self.ds_a1,
            source_b=self.ds_a2,
            status=ReconciliationJob.Status.COMPLETED,
        )
        self.recon_res_a = ReconciliationResult.objects.create(
            organization=self.org_a,
            job=self.recon_job_a,
            employee_identifier="EMP-1",
            field_name="department",
            mismatch_type=ReconciliationResult.MismatchType.DATE_MISMATCH,
            severity=ValidationRule.Severity.MEDIUM,
        )
        self.match_a = EmployeeMatch.objects.create(
            organization=self.org_a,
            source_a=self.ds_a1,
            source_b=self.ds_a2,
            employee_identifier="EMP-1",
            match_type=EmployeeMatch.MatchType.EXACT_ID,
        )
        self.inv_a = AIInvestigation.objects.create(
            organization=self.org_a,
            title="Viewer Test Investigation",
            investigation_summary="Summary",
        )
        self.exec_a = IntegrationExecution.objects.create(
            organization=self.org_a,
            data_source=self.ds_a1,
            status=IntegrationExecution.Status.FAILED,
        )
        self.webhook_a = WebhookEndpoint.objects.create(
            organization=self.org_a,
            name="Hook A",
            url="https://hooks.example.test/a",
        )
        self.delivery_a = WebhookDelivery.objects.create(
            organization=self.org_a,
            endpoint=self.webhook_a,
            event_type="SYNC_COMPLETED",
            payload_json={"ok": True},
            status=WebhookDelivery.Status.FAILED,
        )

    def test_viewer_can_read_permitted_endpoints_and_is_isolated_to_own_tenant(self):
        self.client.force_authenticate(user=self.viewer_a)
        for url_name, kwargs in (
            ("dashboard-summary", {}),
            ("demo-workflow", {}),
            ("executive-analytics", {}),
            ("monitoring-summary", {}),
            ("validationrule-list", {}),
            ("validationresult-list", {}),
            ("reconciliationjob-list", {}),
            ("reconciliationresult-list", {}),
            ("employeematch-list", {}),
            ("aiinvestigation-list", {}),
            ("execution-list", {}),
            ("webhookdelivery-list", {}),
            ("slapolicy-list", {}),
            ("report-export", {"report_type": "employees"}),
        ):
            res = self.client.get(reverse(url_name, kwargs=kwargs))
            self.assertEqual(res.status_code, status.HTTP_200_OK, f"Failed GET {url_name}")

        # Tenant isolation: Org B object returns 404 for Org A viewer
        res_other = self.client.get(reverse("datasource-detail", args=[self.ds_b.id]))
        self.assertEqual(res_other.status_code, status.HTTP_404_NOT_FOUND)

    def test_viewer_receives_403_for_all_mutations_and_retries(self):
        self.client.force_authenticate(user=self.viewer_a)

        forbidden_requests = [
            (reverse("datasource-test-connection", args=[self.ds_a1.id]), {}, "post"),
            (reverse("datasource-sync", args=[self.ds_a1.id]), {}, "post"),
            (reverse("validationrule-run-scan"), {}, "post"),
            (
                reverse("validationresult-detail", args=[self.val_res_a.id]),
                {"status": ValidationResult.Status.RESOLVED},
                "patch",
            ),
            (
                reverse("reconciliationjob-run-job"),
                {"source_a": str(self.ds_a1.id), "source_b": str(self.ds_a2.id)},
                "post",
            ),
            (
                reverse("reconciliationresult-detail", args=[self.recon_res_a.id]),
                {"resolution_status": ReconciliationResult.ResolutionStatus.RESOLVED},
                "patch",
            ),
            (
                reverse("employeematch-resolve"),
                {"source_a": str(self.ds_a1.id), "source_b": str(self.ds_a2.id)},
                "post",
            ),
            (
                reverse("employeematch-detail", args=[self.match_a.id]),
                {"review_status": EmployeeMatch.ReviewStatus.CONFIRMED},
                "patch",
            ),
            (
                reverse("aiinvestigation-list"),
                {"title": "Blocked Investigation"},
                "post",
            ),
            (reverse("execution-retry", args=[self.exec_a.id]), {}, "post"),
            (reverse("webhookdelivery-retry", args=[self.delivery_a.id]), {}, "post"),
            (
                reverse("slapolicy-list"),
                {"data_source": str(self.ds_a1.id), "freshness_sla_hours": 12},
                "post",
            ),
        ]

        for url, payload, method in forbidden_requests:
            res = getattr(self.client, method)(url, payload, format="json")
            self.assertEqual(
                res.status_code,
                status.HTTP_403_FORBIDDEN,
                f"Expected 403 for {method.upper()} {url}, got {res.status_code}",
            )

    def test_analyst_and_admin_permissions_preserved(self):
        self.client.force_authenticate(user=self.analyst_a)
        res_inv = self.client.post(
            reverse("aiinvestigation-list"),
            {"title": "Analyst Investigation"},
            format="json",
        )
        self.assertEqual(res_inv.status_code, status.HTTP_201_CREATED)

        self.client.force_authenticate(user=self.admin_a)
        res_hook = self.client.post(
            reverse("webhook-list"),
            {"name": "Admin Hook", "url": "https://hooks.example.test/admin"},
            format="json",
        )
        self.assertEqual(res_hook.status_code, status.HTTP_201_CREATED)


class ProvisionDemoViewerCommandTests(APITestCase):
    def test_fails_safely_when_organization_missing(self):
        with patch.dict(os.environ, {"DEMO_VIEWER_PASSWORD": "StrongViewerPassword123!"}):
            with self.assertRaises(CommandError):
                call_command("provision_demo_viewer")

    def test_fails_safely_when_password_missing_or_short(self):
        Organization.objects.create(
            name="Northstar Global Enterprises",
            slug="northstar-global-enterprises",
        )
        for bad_pw in ("", "short"):
            with patch.dict(os.environ, {"DEMO_VIEWER_PASSWORD": bad_pw}):
                with self.assertRaises(CommandError):
                    call_command("provision_demo_viewer")

    def test_idempotent_provisioning_preserves_existing_admin_and_never_prints_secret(self):
        org = Organization.objects.create(
            name="Northstar Global Enterprises",
            slug="northstar-global-enterprises",
        )
        admin = User.objects.create_user(
            username="demo_northstar_global_enterpr",
            email="demo@northstar-global-enterprises.example.test",
            password="ExistingAdminPassword123!",
            organization=org,
            role=User.Role.ADMIN,
            is_staff=True,
        )
        admin_pw_hash = admin.password
        viewer_secret = "StrongViewerPassword!987654"

        out1 = StringIO()
        with patch.dict(os.environ, {"DEMO_VIEWER_PASSWORD": viewer_secret}):
            call_command("provision_demo_viewer", stdout=out1)

        self.assertNotIn(viewer_secret, out1.getvalue())
        viewer = User.objects.get(username="northstar_demo_viewer")
        self.assertEqual(viewer.organization_id, org.id)
        self.assertEqual(viewer.role, User.Role.VIEWER)
        self.assertFalse(viewer.is_staff)
        self.assertFalse(viewer.is_superuser)
        self.assertTrue(viewer.is_active)
        self.assertTrue(viewer.check_password(viewer_secret))

        # Second run is idempotent and does not alter existing admin
        out2 = StringIO()
        with patch.dict(os.environ, {"DEMO_VIEWER_PASSWORD": viewer_secret}):
            call_command("provision_demo_viewer", stdout=out2)

        self.assertEqual(User.objects.filter(username="northstar_demo_viewer").count(), 1)
        self.assertNotIn(viewer_secret, out2.getvalue())

        admin.refresh_from_db()
        self.assertEqual(admin.role, User.Role.ADMIN)
        self.assertEqual(admin.password, admin_pw_hash)
        self.assertTrue(admin.is_staff)
