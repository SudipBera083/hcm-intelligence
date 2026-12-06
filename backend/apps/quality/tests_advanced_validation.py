from datetime import date
from decimal import Decimal

from django.test import TestCase, override_settings

from apps.accounts.models import Organization
from apps.employees.models import Assignment, Employee
from apps.integrations.models import AuditLog, DataSource
from apps.integrations.tasks import dispatch_background_task, task_sync_data_source
from apps.quality.models import ValidationResult, ValidationRule
from apps.quality.services.validation_engine import run_validation_scan


class AdvancedValidationEngineTests(TestCase):
    """Day 13.2: Enterprise lifecycle, assignment, manager, and compensation validation tests."""

    def setUp(self):
        self.org = Organization.objects.create(name="Adv Val Org", slug="adv-val-org")
        self.org_b = Organization.objects.create(name="Other Val Org", slug="other-val-org")
        self.ds_a = DataSource.objects.create(
            organization=self.org,
            name="Oracle Fusion",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_b = DataSource.objects.create(
            organization=self.org,
            name="Workday",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.ds_other_org = DataSource.objects.create(
            organization=self.org_b,
            name="Org B HRIS",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )
        self.as_of = date(2026, 6, 15)

    def _rule(self, code: str, target: str = "assignment", severity: str = "HIGH", cfg=None):
        return ValidationRule.objects.create(
            organization=self.org,
            rule_code=code,
            name=f"Rule {code}",
            category=ValidationRule.Category.BUSINESS_RULE,
            severity=severity,
            target_field=target,
            rule_config_json=cfg or {},
        )

    def test_val_011_missing_primary_assignment_respects_effective_dates(self):
        self._rule("VAL-011", "is_primary")
        emp_ok = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="E1",
            employee_number="EMP-1",
            full_name="Valid Primary",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_ok,
            data_source=self.ds_a,
            external_assignment_id="A1",
            assignment_number="ASG-1",
            assignment_status="ACTIVE",
            is_primary=True,
            effective_start_date=date(2025, 1, 1),
        )

        emp_hist_only = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="E2",
            employee_number="EMP-2",
            full_name="Expired Primary",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_hist_only,
            data_source=self.ds_a,
            external_assignment_id="A2",
            assignment_number="ASG-2",
            assignment_status="ACTIVE",
            is_primary=True,
            effective_start_date=date(2024, 1, 1),
            effective_end_date=date(2025, 12, 31),
        )

        summary = run_validation_scan(self.org, as_of_date=self.as_of)
        self.assertEqual(summary["failures_found"], 1)
        res = ValidationResult.objects.get(organization=self.org)
        self.assertEqual(res.employee_id, emp_hist_only.id)
        self.assertEqual(res.rule.rule_code, "VAL-011")

    def test_val_012_overlapping_primary_vs_sequential_history(self):
        self._rule("VAL-012", "is_primary", severity="CRITICAL")
        emp_seq = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="E-SEQ",
            employee_number="EMP-SEQ",
            full_name="Sequential History",
            employment_status="ACTIVE",
        )
        # Non-overlapping sequential primary assignments: valid
        Assignment.objects.create(
            organization=self.org,
            employee=emp_seq,
            data_source=self.ds_a,
            external_assignment_id="SEQ-1",
            assignment_number="ASG-SEQ-1",
            assignment_status="ACTIVE",
            is_primary=True,
            effective_start_date=date(2025, 1, 1),
            effective_end_date=date(2025, 12, 31),
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_seq,
            data_source=self.ds_a,
            external_assignment_id="SEQ-2",
            assignment_number="ASG-SEQ-2",
            assignment_status="ACTIVE",
            is_primary=True,
            effective_start_date=date(2026, 1, 1),
        )

        emp_overlap = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="E-OVL",
            employee_number="EMP-OVL",
            full_name="Overlapping Primary",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_overlap,
            data_source=self.ds_a,
            external_assignment_id="OVL-1",
            assignment_number="ASG-OVL-1",
            assignment_status="ACTIVE",
            is_primary=True,
            effective_start_date=date(2025, 1, 1),
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_overlap,
            data_source=self.ds_a,
            external_assignment_id="OVL-2",
            assignment_number="ASG-OVL-2",
            assignment_status="ACTIVE",
            is_primary=True,
            effective_start_date=date(2026, 1, 1),
        )

        summary = run_validation_scan(self.org, as_of_date=self.as_of)
        self.assertEqual(summary["failures_found"], 1)
        res = ValidationResult.objects.get(organization=self.org)
        self.assertEqual(res.employee_id, emp_overlap.id)
        self.assertIn("ASG-OVL-1 vs ASG-OVL-2", res.error_description)

    def test_val_013_terminated_employee_with_active_vs_historical_assignment(self):
        self._rule("VAL-013", "assignment_status", severity="CRITICAL")
        emp_term_bad = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="T1",
            employee_number="TERM-1",
            full_name="Terminated Bad",
            employment_status="TERMINATED",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_term_bad,
            data_source=self.ds_a,
            external_assignment_id="TA1",
            assignment_number="ASG-TA1",
            assignment_status="ACTIVE",
            effective_start_date=date(2024, 1, 1),
        )

        emp_term_hist = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="T2",
            employee_number="TERM-2",
            full_name="Terminated Historical",
            employment_status="TERMINATED",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_term_hist,
            data_source=self.ds_a,
            external_assignment_id="TA2",
            assignment_number="ASG-TA2",
            assignment_status="ACTIVE",
            effective_start_date=date(2024, 1, 1),
            effective_end_date=date(2025, 12, 31),
        )

        summary = run_validation_scan(self.org, as_of_date=self.as_of)
        self.assertEqual(summary["failures_found"], 1)
        self.assertEqual(
            ValidationResult.objects.get(organization=self.org).employee_id,
            emp_term_bad.id,
        )

    def test_val_014_invalid_assignment_dates(self):
        self._rule("VAL-014", "effective_end_date")
        emp = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="D1",
            employee_number="EMP-D1",
            full_name="Date Check",
            hire_date=date(2025, 5, 1),
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp,
            data_source=self.ds_a,
            external_assignment_id="DA1",
            assignment_number="ASG-DA1",
            effective_start_date=date(2025, 6, 1),
            effective_end_date=date(2025, 5, 1),
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp,
            data_source=self.ds_a,
            external_assignment_id="DA2",
            assignment_number="ASG-DA2",
            effective_start_date=date(2025, 4, 1),
        )

        summary = run_validation_scan(self.org, as_of_date=self.as_of)
        self.assertEqual(summary["failures_found"], 2)

    def test_val_015_manager_hierarchy_cross_source_and_org_isolation(self):
        self._rule("VAL-015", "manager_employee_number")
        # Manager exists ONLY in ds_b (same org) -> legitimate cross-source reference
        Employee.objects.create(
            organization=self.org,
            data_source=self.ds_b,
            external_record_id="MGR-B",
            employee_number="MGR-100",
            full_name="Cross Source Manager",
            employment_status="ACTIVE",
        )
        # Manager in org_b -> must NOT satisfy org_a
        Employee.objects.create(
            organization=self.org_b,
            data_source=self.ds_other_org,
            external_record_id="MGR-ORGB",
            employee_number="MGR-ORGB",
            full_name="Other Org Manager",
            employment_status="ACTIVE",
        )
        # Terminated manager in org_a
        Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="MGR-TERM",
            employee_number="MGR-TERM",
            full_name="Former Manager",
            employment_status="TERMINATED",
        )

        emp_ok = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="E-OK",
            employee_number="EMP-OK",
            full_name="Valid Report",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_ok,
            data_source=self.ds_a,
            external_assignment_id="A-OK",
            assignment_status="ACTIVE",
            manager_employee_number="MGR-100",
        )

        emp_self = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="E-SELF",
            employee_number="EMP-SELF",
            full_name="Self Manager",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_self,
            data_source=self.ds_a,
            external_assignment_id="A-SELF",
            assignment_status="ACTIVE",
            manager_employee_number="EMP-SELF",
        )

        emp_cross_org = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="E-XORG",
            employee_number="EMP-XORG",
            full_name="Broken Cross Org Manager",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_cross_org,
            data_source=self.ds_a,
            external_assignment_id="A-XORG",
            assignment_status="ACTIVE",
            manager_employee_number="MGR-ORGB",
        )

        emp_term_mgr = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="E-TMGR",
            employee_number="EMP-TMGR",
            full_name="Terminated Manager Report",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_term_mgr,
            data_source=self.ds_a,
            external_assignment_id="A-TMGR",
            assignment_status="ACTIVE",
            manager_employee_number="MGR-TERM",
        )

        summary = run_validation_scan(self.org, data_source=self.ds_a, as_of_date=self.as_of)
        self.assertEqual(summary["failures_found"], 3)
        flagged_emp_ids = set(
            ValidationResult.objects.filter(organization=self.org).values_list(
                "employee_id", flat=True
            )
        )
        self.assertNotIn(emp_ok.id, flagged_emp_ids)
        self.assertEqual(flagged_emp_ids, {emp_self.id, emp_cross_org.id, emp_term_mgr.id})

    def test_val_016_and_val_017_currency_authority_and_ties(self):
        self._rule("VAL-016", "salary_amount")
        val_017 = self._rule("VAL-017", "salary_currency", cfg={})
        Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="C1",
            employee_number="C1",
            full_name="Peer 1",
            employment_status="ACTIVE",
            department="Engineering",
            salary_amount=Decimal("120000.00"),
            salary_currency="USD",
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="C2",
            employee_number="C2",
            full_name="Peer 2",
            employment_status="ACTIVE",
            department="Engineering",
            salary_amount=Decimal("130000.00"),
            salary_currency="USD",
        )
        emp_eur = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="C3",
            employee_number="C3",
            full_name="Currency Outlier",
            employment_status="ACTIVE",
            department="Engineering",
            salary_amount=Decimal("125000.00"),
            salary_currency="EUR",
        )
        emp_zero = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="C4",
            employee_number="C4",
            full_name="Zero Salary",
            employment_status="ACTIVE",
            department="Engineering",
            salary_amount=Decimal("0.00"),
            salary_currency="USD",
        )
        emp_no_curr = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="C5",
            employee_number="C5",
            full_name="Missing Currency",
            employment_status="ACTIVE",
            department="Engineering",
            salary_amount=Decimal("95000.00"),
            salary_currency="",
        )

        # Default allow_dominant_fallback=False: VAL-017 must NOT flag EUR without expected_currency
        summary = run_validation_scan(self.org, as_of_date=self.as_of)
        self.assertEqual(summary["failures_found"], 2)
        codes = {
            (r.employee_id, r.rule.rule_code)
            for r in ValidationResult.objects.filter(organization=self.org).select_related("rule")
        }
        self.assertEqual(codes, {(emp_zero.id, "VAL-016"), (emp_no_curr.id, "VAL-016")})

        # Opt-in allow_dominant_fallback=True: emits non-authoritative variance for EUR
        val_017.rule_config_json = {"allow_dominant_fallback": True}
        val_017.save(update_fields=["rule_config_json"])
        summary = run_validation_scan(self.org, as_of_date=self.as_of)
        self.assertEqual(summary["failures_found"], 3)
        eur_res = ValidationResult.objects.get(
            organization=self.org, employee=emp_eur, rule=val_017
        )
        self.assertIn("non-authoritative", eur_res.error_description.lower())

        # Explicit expected_currency="USD": authoritative mismatch
        val_017.rule_config_json = {"expected_currency": "USD"}
        val_017.save(update_fields=["rule_config_json"])
        run_validation_scan(self.org, as_of_date=self.as_of)
        eur_res = ValidationResult.objects.get(
            organization=self.org, employee=emp_eur, rule=val_017
        )
        self.assertIn("expected_currency", eur_res.error_description)

        # 50/50 tie with allow_dominant_fallback=True must NOT flag either currency
        Employee.objects.filter(organization=self.org).delete()
        val_017.rule_config_json = {"allow_dominant_fallback": True}
        val_017.save(update_fields=["rule_config_json"])
        Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="T1",
            employee_number="T1",
            full_name="US",
            employment_status="ACTIVE",
            department="Product",
            salary_amount=Decimal("100000"),
            salary_currency="USD",
        )
        Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="T2",
            employee_number="T2",
            full_name="EU",
            employment_status="ACTIVE",
            department="Product",
            salary_amount=Decimal("90000"),
            salary_currency="EUR",
        )
        self.assertEqual(run_validation_scan(self.org)["failures_found"], 0)

    def test_val_018_currency_safe_median_mad_and_skewed_distributions(self):
        rule = self._rule(
            "VAL-018",
            "salary_amount",
            severity="LOW",
            cfg={"min_sample_size": 5, "z_threshold": 3.5},
        )
        # Small sample (<5): 0 outliers
        for i in range(4):
            Employee.objects.create(
                organization=self.org,
                data_source=self.ds_a,
                external_record_id=f"S-{i}",
                employee_number=f"S-{i}",
                full_name=f"Sample {i}",
                department="Sales",
                salary_amount=Decimal("100000.00") if i < 3 else Decimal("900000.00"),
                salary_currency="USD",
            )
        self.assertEqual(run_validation_scan(self.org)["failures_found"], 0)

        # Zero MAD (5 identical salaries): 0 outliers
        Employee.objects.filter(organization=self.org).delete()
        for i in range(5):
            Employee.objects.create(
                organization=self.org,
                data_source=self.ds_a,
                external_record_id=f"ZV-{i}",
                employee_number=f"ZV-{i}",
                full_name=f"Zero Var {i}",
                department="Sales",
                salary_amount=Decimal("100000.00"),
                salary_currency="USD",
            )
        self.assertEqual(run_validation_scan(self.org)["failures_found"], 0)

        # Mixed USD & INR in same department: INR 2.5M..3.2M normal vs USD 100k..120k must NOT mix
        Employee.objects.filter(organization=self.org).delete()
        usd_peers = [100000, 105000, 110000, 115000, 120000]
        for idx, amt in enumerate(usd_peers):
            Employee.objects.create(
                organization=self.org,
                data_source=self.ds_a,
                external_record_id=f"USD-{idx}",
                employee_number=f"USD-{idx}",
                full_name=f"USD {idx}",
                department="Engineering",
                salary_amount=Decimal(str(amt)),
                salary_currency="USD",
            )
        usd_outlier = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="USD-OUT",
            employee_number="USD-OUT",
            full_name="USD Outlier",
            department="Engineering",
            salary_amount=Decimal("950000.00"),
            salary_currency="USD",
        )

        inr_peers = [2400000, 2500000, 2600000, 2700000, 2800000]
        for idx, amt in enumerate(inr_peers):
            Employee.objects.create(
                organization=self.org,
                data_source=self.ds_a,
                external_record_id=f"INR-{idx}",
                employee_number=f"INR-{idx}",
                full_name=f"INR {idx}",
                department="Engineering",
                salary_amount=Decimal(str(amt)),
                salary_currency="INR",
            )
        inr_outlier = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="INR-OUT",
            employee_number="INR-OUT",
            full_name="INR Outlier",
            department="Engineering",
            salary_amount=Decimal("25000000.00"),
            salary_currency="INR",
        )

        summary = run_validation_scan(self.org)
        self.assertEqual(summary["failures_found"], 2)
        flagged_ids = set(
            ValidationResult.objects.filter(organization=self.org, rule=rule).values_list(
                "employee_id", flat=True
            )
        )
        self.assertEqual(flagged_ids, {usd_outlier.id, inr_outlier.id})
        for res in ValidationResult.objects.filter(organization=self.org, rule=rule):
            self.assertIn("not a confirmed error", res.error_description.lower())

    def test_val_014_reports_both_concurrent_date_violations(self):
        self._rule("VAL-014", "effective_end_date")
        emp = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="BOTH-1",
            employee_number="BOTH-1",
            full_name="Both Dates Bad",
            hire_date=date(2025, 6, 1),
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp,
            data_source=self.ds_a,
            external_assignment_id="BOTH-A1",
            assignment_number="ASG-BOTH",
            effective_start_date=date(2025, 5, 1),
            effective_end_date=date(2025, 4, 1),
        )
        summary = run_validation_scan(self.org, as_of_date=self.as_of)
        self.assertEqual(summary["failures_found"], 2)

    def test_val_012_same_day_transition_and_future_dated_assignments(self):
        r12 = self._rule("VAL-012", "is_primary", cfg={"allow_same_day_transition": False})
        emp = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="SD-1",
            employee_number="SD-1",
            full_name="Same Day",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp,
            data_source=self.ds_a,
            external_assignment_id="SD-A1",
            assignment_number="ASG-SD1",
            assignment_status="ACTIVE",
            is_primary=True,
            effective_start_date=date(2025, 1, 1),
            effective_end_date=date(2025, 12, 31),
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp,
            data_source=self.ds_a,
            external_assignment_id="SD-A2",
            assignment_number="ASG-SD2",
            assignment_status="ACTIVE",
            is_primary=True,
            effective_start_date=date(2025, 12, 31),
        )
        # Strict inclusive [start, end] flags same-day transition
        self.assertEqual(run_validation_scan(self.org, as_of_date=self.as_of)["failures_found"], 1)

        # Explicit allow_same_day_transition=True permits exact handoff
        r12.rule_config_json = {"allow_same_day_transition": True}
        r12.save(update_fields=["rule_config_json"])
        self.assertEqual(run_validation_scan(self.org, as_of_date=self.as_of)["failures_found"], 0)

        # Future-dated assignment does not satisfy VAL-011 current primary requirement
        r12.is_active = False
        r12.save(update_fields=["is_active"])
        self._rule("VAL-011", "is_primary")
        emp_future = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="FUT-1",
            employee_number="FUT-1",
            full_name="Future Start",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp_future,
            data_source=self.ds_a,
            external_assignment_id="FUT-A1",
            assignment_number="ASG-FUT",
            assignment_status="ACTIVE",
            is_primary=True,
            effective_start_date=date(2026, 8, 1),
        )
        summary = run_validation_scan(self.org, as_of_date=self.as_of)
        self.assertEqual(summary["failures_found"], 1)
        self.assertEqual(
            ValidationResult.objects.get(organization=self.org).employee_id, emp_future.id
        )

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_standalone_mock_assignments_update_and_missing_employee_audit(self):
        ds = DataSource.objects.create(
            organization=self.org,
            name="Mock HRIS Two-Phase",
            source_type=DataSource.SourceType.MOCK_HRIS,
            config_json={
                "mock_employees": [
                    {
                        "external_record_id": "TP-EMP-1",
                        "employee_number": "EMP-TP1",
                        "first_name": "Liam",
                        "last_name": "Chen",
                        "email": "liam@example.com",
                        "employment_status": "ACTIVE",
                        "hire_date": "2024-01-10",
                        "department": "Engineering",
                        "salary_amount": "120000.00",
                    }
                ]
            },
        )
        dispatch_background_task(
            task_sync_data_source,
            self.org,
            task_name="sync_data_source",
            idempotency_key="tp:phase1",
            data_source_id=str(ds.id),
        )
        self.assertEqual(Employee.objects.filter(organization=self.org, data_source=ds).count(), 1)

        # Phase 2: standalone mock_assignments WITHOUT mock_employees + one missing/cross-org ref
        ds.config_json = {
            "mock_assignments": [
                {
                    "external_assignment_id": "TP-ASG-1",
                    "employee_external_id": "TP-EMP-1",
                    "assignment_number": "ASG-TP1",
                    "assignment_status": "ACTIVE",
                    "job_title": "Staff Engineer",
                    "department": "Engineering",
                    "manager_employee_number": "EMP-TP1",
                    "effective_start_date": "2024-01-10",
                    "is_primary": True,
                },
                {
                    "external_assignment_id": "TP-ASG-ORPHAN",
                    "employee_external_id": "NON-EXISTENT-EMP",
                    "assignment_number": "ASG-ORPHAN",
                    "assignment_status": "ACTIVE",
                },
            ]
        }
        ds.save(update_fields=["config_json"])
        dispatch_background_task(
            task_sync_data_source,
            self.org,
            task_name="sync_data_source",
            idempotency_key="tp:phase2",
            data_source_id=str(ds.id),
        )
        self.assertEqual(
            Assignment.objects.filter(organization=self.org, data_source=ds).count(), 1
        )
        self.assertEqual(
            AuditLog.objects.filter(
                organization=self.org, action="ASSIGNMENT_INGESTION_SKIPPED"
            ).count(),
            1,
        )

        # Phase 3: update existing assignment on repeated sync without duplicates
        ds.config_json = {
            "mock_assignments": [
                {
                    "external_assignment_id": "TP-ASG-1",
                    "employee_external_id": "TP-EMP-1",
                    "assignment_number": "ASG-TP1",
                    "assignment_status": "ACTIVE",
                    "job_title": "Principal Engineer",
                    "department": "Architecture",
                    "manager_employee_number": "EMP-MGR-9",
                    "effective_start_date": "2024-01-10",
                    "is_primary": True,
                }
            ]
        }
        ds.save(update_fields=["config_json"])
        dispatch_background_task(
            task_sync_data_source,
            self.org,
            task_name="sync_data_source",
            idempotency_key="tp:phase3",
            data_source_id=str(ds.id),
        )
        self.assertEqual(
            Assignment.objects.filter(organization=self.org, data_source=ds).count(), 1
        )
        asg = Assignment.objects.get(organization=self.org, data_source=ds)
        self.assertEqual(asg.job_title, "Principal Engineer")
        self.assertEqual(asg.manager_employee_number, "EMP-MGR-9")

    def test_val_001_through_010_registry_regression_smoke_test(self):
        for code, target in [
            ("VAL-001", "employee_number"),
            ("VAL-002", "employee_number"),
            ("VAL-003", "full_name"),
            ("VAL-004", "email"),
            ("VAL-005", "employment_status"),
            ("VAL-006", "hire_date"),
            ("VAL-007", "effective_date"),
            ("VAL-008", "salary_amount"),
            ("VAL-009", "salary_amount"),
            ("VAL-010", "assignment_status"),
        ]:
            self._rule(code, target)

        bad_emp = Employee.objects.create(
            organization=self.org,
            data_source=self.ds_a,
            external_record_id="BAD-CORE",
            employee_number="",
            full_name="",
            email="not-an-email",
            employment_status="UNKNOWN",
            hire_date=None,
            effective_date=None,
            salary_amount=Decimal("-10.00"),
        )
        Assignment.objects.create(
            organization=self.org,
            employee=bad_emp,
            data_source=self.ds_a,
            external_assignment_id="BAD-ASG",
            assignment_number="ASG-BAD",
            assignment_status="BOGUS",
        )
        summary = run_validation_scan(self.org)
        # Triggers VAL-001, 003, 004, 005, 006, 007, 009, 010 (8 rules)
        self.assertEqual(summary["failures_found"], 8)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=True)
    def test_mock_hris_assignment_extraction_and_idempotent_resync(self):
        ds = DataSource.objects.create(
            organization=self.org,
            name="Mock HRIS Full",
            source_type=DataSource.SourceType.MOCK_HRIS,
            config_json={
                "mock_employees": [
                    {
                        "external_record_id": "M-EMP-1",
                        "employee_number": "EMP-M1",
                        "first_name": "Mira",
                        "last_name": "Patel",
                        "email": "mira@example.com",
                        "employment_status": "ACTIVE",
                        "hire_date": "2024-03-01",
                        "department": "Finance",
                        "salary_amount": "110000.00",
                    }
                ],
                "mock_assignments": [
                    {
                        "external_assignment_id": "M-ASG-1",
                        "employee_external_id": "M-EMP-1",
                        "assignment_number": "ASG-M1",
                        "assignment_status": "ACTIVE",
                        "job_title": "Senior Analyst",
                        "department": "Finance",
                        "legal_employer": "US Corp",
                        "location": "New York",
                        "manager_employee_number": "EMP-M1",
                        "effective_start_date": "2024-03-01",
                        "is_primary": True,
                    }
                ],
            },
        )

        run1, created1 = dispatch_background_task(
            task_sync_data_source,
            self.org,
            task_name="sync_data_source",
            idempotency_key="mock-asg:sync",
            data_source_id=str(ds.id),
        )
        self.assertTrue(created1)
        self.assertEqual(Employee.objects.filter(organization=self.org, data_source=ds).count(), 1)
        self.assertEqual(
            Assignment.objects.filter(organization=self.org, data_source=ds).count(), 1
        )
        asg = Assignment.objects.get(organization=self.org, data_source=ds)
        self.assertEqual(asg.manager_employee_number, "EMP-M1")

        # Repeated sync is idempotent
        run2, created2 = dispatch_background_task(
            task_sync_data_source,
            self.org,
            task_name="sync_data_source",
            idempotency_key="mock-asg:sync",
            data_source_id=str(ds.id),
        )
        self.assertTrue(created2)
        self.assertEqual(run2.result_json["records_created"], 0)
        self.assertEqual(run2.result_json["records_unchanged"], 1)
        self.assertEqual(
            Assignment.objects.filter(organization=self.org, data_source=ds).count(), 1
        )
