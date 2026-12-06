from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.accounts.models import Organization
from apps.employees.models import Employee
from apps.integrations.models import DataSource
from apps.quality.models import (
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)
from apps.quality.services.reconciliation_engine import run_reconciliation
from apps.quality.services.validation_engine import _resolve_handler, run_validation_scan


class ReconciliationEngineEdgeCaseTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Rec Edge Org", slug="rec-edge-org")
        self.src_a = DataSource.objects.create(
            organization=self.org,
            name="Source A",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.src_b = DataSource.objects.create(
            organization=self.org,
            name="Source B",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )

    def test_duplicate_and_missing_in_a_and_b_create_expected_results(self):
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-DUP-1",
            employee_number="E-DUP",
            full_name="Dup User",
            email="dup@example.test",
            department="Eng",
            employment_status="ACTIVE",
            hire_date=date(2023, 1, 1),
            salary_amount=Decimal("100000"),
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-DUP-2",
            employee_number="E-DUP",
            full_name="Dup User",
            email="dup@example.test",
            department="Eng",
            employment_status="ACTIVE",
            hire_date=date(2023, 1, 1),
            salary_amount=Decimal("100000"),
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_a,
            external_record_id="A-ONLY",
            employee_number="E-ONLY-A",
            full_name="Only A",
            email="onlya@example.test",
            department="Eng",
            employment_status="ACTIVE",
            hire_date=date(2023, 1, 1),
            salary_amount=Decimal("100000"),
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.src_b,
            external_record_id="B-ONLY",
            employee_number="E-ONLY-B",
            full_name="Only B",
            email="onlyb@example.test",
            department="Eng",
            employment_status="ACTIVE",
            hire_date=date(2023, 1, 1),
            salary_amount=Decimal("100000"),
        )

        job = run_reconciliation(self.org, self.src_a, self.src_b)
        self.assertEqual(job.duplicate_count, 1)
        self.assertEqual(job.missing_in_a_count, 1)
        self.assertEqual(job.missing_in_b_count, 2)

        mismatch_types = set(
            ReconciliationResult.objects.filter(job=job).values_list("mismatch_type", flat=True)
        )
        self.assertEqual(
            mismatch_types,
            {
                ReconciliationResult.MismatchType.DUPLICATE_RECORD,
                ReconciliationResult.MismatchType.MISSING_IN_SOURCE_A,
                ReconciliationResult.MismatchType.MISSING_IN_SOURCE_B,
            },
        )


class ValidationEngineRuleDispatchTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Val Edge Org", slug="val-edge-org")
        self.src = DataSource.objects.create(
            organization=self.org,
            name="Val Source",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )

    def test_custom_rule_types_resolve_and_generic_required_evaluates(self):
        custom_rule = ValidationRule.objects.create(
            organization=self.org,
            rule_code="VAL-CUSTOM-DEPT",
            name="Department Required",
            category=ValidationRule.Category.COMPLETENESS,
            severity=ValidationRule.Severity.MEDIUM,
            target_field="department",
            rule_config_json={"rule_type": "required"},
        )
        evaluator = _resolve_handler(custom_rule)
        self.assertIsNotNone(evaluator)

        Employee.objects.create(
            organization=self.org,
            data_source=self.src,
            external_record_id="EXT-1",
            employee_number="EMP-1",
            full_name="No Dept",
            email="nodept@example.test",
            department="",
            employment_status="ACTIVE",
            hire_date=date(2023, 1, 1),
            salary_amount=Decimal("90000"),
        )

        summary = run_validation_scan(self.org)
        self.assertGreaterEqual(summary["failures_found"], 1)
        self.assertTrue(
            ValidationResult.objects.filter(
                organization=self.org,
                rule=custom_rule,
                field_name="department",
            ).exists()
        )
