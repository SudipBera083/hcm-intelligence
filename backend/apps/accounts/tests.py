from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Organization, User


class AuthAndIsolationTests(APITestCase):
    def test_register_creates_organization_and_admin_user(self):
        url = reverse("auth_register")
        payload = {
            "username": "alice",
            "email": "alice@example.test",
            "password": "StrongPassword123!",
            "organization_name": "Northstar HR",
        }
        res = self.client.post(url, payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertIn("access", res.data)
        self.assertIn("refresh", res.data)
        self.assertEqual(res.data["user"]["organization"]["name"], "Northstar HR")
        self.assertEqual(User.objects.get(username="alice").role, User.Role.ADMIN)

    def test_me_requires_authentication(self):
        res = self.client.get(reverse("auth_me"))
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_and_me_returns_org_profile(self):
        org = Organization.objects.create(name="Beta Corp", slug="beta-corp")
        User.objects.create_user(
            username="bob",
            email="bob@example.test",
            password="StrongPassword123!",
            organization=org,
        )
        login_res = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "bob", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_res.data['access']}")
        me_res = self.client.get(reverse("auth_me"))
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data["organization"]["slug"], "beta-corp")
