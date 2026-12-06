import csv
import io
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Organization, User
from apps.employees.models import Employee
from apps.integrations.models import DataSource, IntegrationExecution
from apps.quality.models import (
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)
from apps.quality.services.export_service import _write_sanitized_row, sanitize_csv_cell


class CSVExportSecurityTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Export Sec Org", slug="export-sec-org")
        self.user = User.objects.create_user(
            username="export_sec_user",
            email="export@example.test",
            password="Password123!",
            organization=self.org,
            role=User.Role.ADMIN,
        )
        self.src = DataSource.objects.create(
            organization=self.org,
            name='=HYPERLINK("http://evil.test","Click")',
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.src_b = DataSource.objects.create(
            organization=self.org,
            name="Safe Source B",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.emp = Employee.objects.create(
            organization=self.org,
            data_source=self.src,
            external_record_id="EXT-EXP-1",
            employee_number="EMP-EXP-1",
            first_name="=CMD()",
            last_name="User",
            full_name="=CMD() User",
            email="  +evil@example.test",
            department="Engineering",
            employment_status="ACTIVE",
            salary_amount=Decimal("-5000.00"),
            salary_currency="USD",
        )
        self.rule = ValidationRule.objects.create(
            organization=self.org,
            rule_code="VAL-009",
            name="Negative Salary",
            category=ValidationRule.Category.BUSINESS_RULE,
            severity=ValidationRule.Severity.CRITICAL,
            target_field="salary_amount",
        )
        ValidationResult.objects.create(
            organization=self.org,
            data_source=self.src,
            employee=self.emp,
            rule=self.rule,
            employee_identifier="EMP-EXP-1",
            severity="CRITICAL",
            field_name="salary_amount",
            actual_value="-cmd|'/C calc'!A0",
            error_description="\t=1+1",
        )
        self.job = ReconciliationJob.objects.create(
            organization=self.org,
            name="@SUM(1,2)",
            source_a=self.src,
            source_b=self.src_b,
            status=ReconciliationJob.Status.COMPLETED,
        )
        ReconciliationResult.objects.create(
            organization=self.org,
            job=self.job,
            employee_identifier="EMP-EXP-1",
            mismatch_type=ReconciliationResult.MismatchType.SALARY_MISMATCH,
            field_name="salary_amount",
            source_a_value="\r=2+2",
            source_b_value="100000.00",
            severity="HIGH",
        )
        IntegrationExecution.objects.create(
            organization=self.org,
            data_source=self.src,
            status=IntegrationExecution.Status.FAILED,
            started_at=timezone.now(),
            completed_at=timezone.now(),
            error_message='  \x0b=IMPORTXML("http://evil.test")',
        )
        self.client.force_authenticate(user=self.user)

    def test_sanitize_csv_cell_neutralizes_formulas_and_preserves_numbers_and_text(self):
        # Formula triggers
        self.assertEqual(sanitize_csv_cell("=1+1"), "'=1+1")
        self.assertEqual(sanitize_csv_cell("+1+1"), "'+1+1")
        self.assertEqual(sanitize_csv_cell("-1+1"), "'-1+1")
        self.assertEqual(sanitize_csv_cell("@SUM(A1)"), "'@SUM(A1)")
        self.assertEqual(sanitize_csv_cell("\t=1+1"), "'\t=1+1")
        self.assertEqual(sanitize_csv_cell("\r=1+1"), "'\r=1+1")

        # Leading whitespace and control characters before formula trigger
        self.assertEqual(sanitize_csv_cell("   =CMD()"), "'   =CMD()")
        self.assertEqual(sanitize_csv_cell("\x00+1"), "'\x00+1")
        self.assertEqual(sanitize_csv_cell("\x0b@SUM(1)"), "'\x0b@SUM(1)")

        # Numeric types (including negative numbers) remain untouched
        self.assertEqual(sanitize_csv_cell(Decimal("-5000.00")), Decimal("-5000.00"))
        self.assertEqual(sanitize_csv_cell(-42), -42)
        self.assertEqual(sanitize_csv_cell(-3.14), -3.14)

        # Legitimate text and None remain intact
        self.assertEqual(sanitize_csv_cell("Maya Lin"), "Maya Lin")
        self.assertEqual(sanitize_csv_cell("Engineering"), "Engineering")
        self.assertEqual(sanitize_csv_cell(None), "")

    def test_all_four_csv_exports_sanitize_formulas_and_preserve_negative_salary(self):
        # 1. Employees export
        emp_res = self.client.get(reverse("report-export", args=["employees"]))
        self.assertEqual(emp_res.status_code, status.HTTP_200_OK)
        self.assertIn("employees_report.csv", emp_res["Content-Disposition"])
        emp_rows = list(csv.reader(io.StringIO(emp_res.content.decode("utf-8"))))
        self.assertEqual(emp_rows[0][0], "External ID")
        self.assertEqual(emp_rows[1][2], "'=CMD() User")
        self.assertEqual(emp_rows[1][3], "'  +evil@example.test")
        self.assertEqual(emp_rows[1][8], "-5000.00")
        self.assertTrue(emp_rows[1][10].startswith("'="))

        # 2. Validations export
        val_res = self.client.get(reverse("report-export", args=["validations"]))
        self.assertEqual(val_res.status_code, status.HTTP_200_OK)
        self.assertIn("validations_report.csv", val_res["Content-Disposition"])
        val_rows = list(csv.reader(io.StringIO(val_res.content.decode("utf-8"))))
        self.assertEqual(val_rows[1][5], "'-cmd|'/C calc'!A0")
        self.assertEqual(val_rows[1][6], "'\t=1+1")

        # 3. Reconciliations export
        rec_res = self.client.get(reverse("report-export", args=["reconciliations"]))
        self.assertEqual(rec_res.status_code, status.HTTP_200_OK)
        self.assertIn("reconciliations_report.csv", rec_res["Content-Disposition"])
        rec_rows = list(csv.reader(io.StringIO(rec_res.content.decode("utf-8"))))
        self.assertEqual(rec_rows[1][0], "'@SUM(1,2)")
        self.assertEqual(rec_rows[1][4], "'\r=2+2")

        # 4. Executions export
        exec_res = self.client.get(reverse("report-export", args=["executions"]))
        self.assertEqual(exec_res.status_code, status.HTTP_200_OK)
        self.assertIn("executions_report.csv", exec_res["Content-Disposition"])
        exec_rows = list(csv.reader(io.StringIO(exec_res.content.decode("utf-8"))))
        self.assertTrue(exec_rows[1][9].startswith("'  \x0b=IMPORTXML"))

        # 5. Unsupported report type preserves 404
        bad_res = self.client.get(reverse("report-export", args=["unknown"]))
        self.assertEqual(bad_res.status_code, status.HTTP_404_NOT_FOUND)

    def test_nul_byte_csv_formula_neutralization_at_export_boundary(self):
        # PostgreSQL TEXT/VARCHAR columns reject NUL (0x00) bytes, so verify
        # NUL-prefixed formula neutralization directly at the CSV writer boundary.
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        _write_sanitized_row(
            writer,
            [
                '  \x00=IMPORTXML("http://evil.test")',
                "\x00+1",
                "Safe status",
            ],
        )
        rows = list(csv.reader(io.StringIO(buffer.getvalue())))
        self.assertEqual(rows[0][0], '\'  \x00=IMPORTXML("http://evil.test")')
        self.assertEqual(rows[0][1], "'\x00+1")
        self.assertEqual(rows[0][2], "Safe status")
