from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.integrations.models import DataSource

from .models import Employee


class EmployeeAPITests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Emp Org", slug="emp-org")
        self.user = User.objects.create_user(
            username="emp_user", password="Password123!", organization=self.org
        )
        self.source = DataSource.objects.create(
            organization=self.org,
            name="Mock Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.source,
            external_record_id="EXT-1",
            employee_number="EMP-001",
            full_name="Jane Doe",
            email="jane.doe@example.test",
            department="Engineering",
            employment_status="ACTIVE",
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.source,
            external_record_id="EXT-2",
            employee_number="EMP-002",
            full_name="John Smith",
            email="john.smith@example.test",
            department="Finance",
            employment_status="TERMINATED",
        )
        self.client.force_authenticate(user=self.user)

    def test_search_and_filter_employees(self):
        res = self.client.get(reverse("employee-list"), {"search": "Jane"})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["employee_number"], "EMP-001")

        res_dept = self.client.get(reverse("employee-list"), {"department": "Finance"})
        self.assertEqual(res_dept.status_code, status.HTTP_200_OK)
        self.assertEqual(res_dept.data["count"], 1)
        self.assertEqual(res_dept.data["results"][0]["employee_number"], "EMP-002")
