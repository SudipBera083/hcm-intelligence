from unittest.mock import MagicMock, patch

import requests
from django.test import TestCase, override_settings

from apps.accounts.models import Organization
from apps.employees.models import Assignment, Employee
from apps.integrations.models import DataSource, IntegrationExecution
from apps.quality.ai_service import (
    GeminiInvestigationService,
    _deterministic_fallback,
    _infer_issue_type,
    _validate_ai_payload,
    gather_investigation_evidence,
)
from apps.quality.models import AIInvestigation, ValidationResult, ValidationRule


class AIServiceFallbackAndMockTests(TestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="AI Test Org", slug="ai-test-org")
        self.src = DataSource.objects.create(
            organization=self.org,
            name="Mock HRIS",
            source_type=DataSource.SourceType.MOCK_HRIS,
        )

    def test_infer_issue_type_covers_reconciliation_validation_and_execution_branches(self):
        self.assertEqual(
            _infer_issue_type(
                "GENERAL",
                {"reconciliation_mismatches": [{"mismatch_type": "SALARY_MISMATCH"}]},
            ),
            "SALARY_MISMATCH",
        )
        self.assertEqual(
            _infer_issue_type(
                "GENERAL",
                {"reconciliation_mismatches": [{"mismatch_type": "STATUS_MISMATCH"}]},
            ),
            "EMPLOYMENT_STATUS_MISMATCH",
        )
        self.assertEqual(
            _infer_issue_type(
                "GENERAL",
                {"reconciliation_mismatches": [{"mismatch_type": "DATE_MISMATCH"}]},
            ),
            "EFFECTIVE_DATE_MISMATCH",
        )
        self.assertEqual(
            _infer_issue_type(
                "GENERAL",
                {"reconciliation_mismatches": [{"mismatch_type": "MISSING_IN_SOURCE_A"}]},
            ),
            "MISSING_EMPLOYEE",
        )
        self.assertEqual(
            _infer_issue_type(
                "GENERAL",
                {"reconciliation_mismatches": [{"mismatch_type": "DUPLICATE_RECORD"}]},
            ),
            "DUPLICATE_EMPLOYEE",
        )
        self.assertEqual(
            _infer_issue_type("GENERAL", {"validation_results": [{"rule_code": "VAL-002"}]}),
            "DUPLICATE_EMPLOYEE",
        )
        self.assertEqual(
            _infer_issue_type("GENERAL", {"validation_results": [{"rule_code": "VAL-010"}]}),
            "ASSIGNMENT_MISMATCH",
        )
        self.assertEqual(
            _infer_issue_type("GENERAL", {"validation_results": [{"rule_code": "VAL-004"}]}),
            "INVALID_EMPLOYEE_INFO",
        )
        self.assertEqual(
            _infer_issue_type("GENERAL", {"integration_executions": [{"status": "FAILED"}]}),
            "INTEGRATION_FAILURE",
        )

    def test_deterministic_fallback_with_empty_and_execution_evidence(self):
        with override_settings(GEMINI_API_KEY=""):
            empty_res = _deterministic_fallback("Empty Check", {}, "AI_DISABLED", "GENERAL")
            self.assertEqual(empty_res["confidence"], "LOW")
            self.assertIn("No matching validation failures", empty_res["confirmed_facts"][0])

            exec_evidence = {
                "integration_executions": [
                    {
                        "ref": "EXEC:Mock HRIS:exec-1",
                        "source": "Mock HRIS",
                        "status": "FAILED",
                        "error_message": "Upstream 503",
                    }
                ]
            }
            exec_res = _deterministic_fallback(
                "Exec Check", exec_evidence, "AI_DISABLED", "GENERAL"
            )
            self.assertEqual(exec_res["severity"], "HIGH")
            self.assertEqual(exec_res["issue_type"], "INTEGRATION_FAILURE")
            self.assertIn("Upstream 503", exec_res["confirmed_facts"][0])
            self.assertIn("EXEC:Mock HRIS:exec-1", exec_res["evidence_references"])

    def test_validate_ai_payload_handles_malformed_and_invalid_enum_values(self):
        self.assertIsNone(_validate_ai_payload(["not-a-dict"], "GENERAL"))
        self.assertIsNone(
            _validate_ai_payload(
                {
                    "investigation_summary": "Summary",
                    "confirmed_facts": [123],
                    "possible_causes": [],
                    "evidence_references": [],
                    "recommended_actions": [],
                },
                "GENERAL",
            )
        )
        self.assertIsNone(
            _validate_ai_payload(
                {
                    "confirmed_facts": [],
                    "possible_causes": [],
                    "evidence_references": [],
                    "recommended_actions": [],
                },
                "GENERAL",
            )
        )

        normalized = _validate_ai_payload(
            {
                "investigation_summary": "  Trimmed summary  ",
                "issue_type": "UNKNOWN_TYPE",
                "severity": "EXTREME",
                "confidence": "CERTAIN",
                "confirmed_facts": ["Fact 1"],
                "possible_causes": ["Cause 1"],
                "evidence_references": ["VAL:VAL-004:EMP-1"],
                "recommended_actions": ["Action 1"],
            },
            "SALARY_MISMATCH",
        )
        self.assertIsNotNone(normalized)
        self.assertEqual(normalized["investigation_summary"], "Trimmed summary")
        self.assertEqual(normalized["issue_type"], "SALARY_MISMATCH")
        self.assertEqual(normalized["severity"], "MEDIUM")
        self.assertEqual(normalized["confidence"], "MEDIUM")

    def test_gather_evidence_and_analyze_issue_missing_key_success_malformed_and_network_error(
        self,
    ):
        emp = Employee.objects.create(
            organization=self.org,
            data_source=self.src,
            external_record_id="EXT-AI-1",
            employee_number="EMP-AI-1",
            first_name="Maya",
            last_name="Lin",
            full_name="Maya Lin",
            email="bad-email",
            employment_status="ACTIVE",
        )
        Assignment.objects.create(
            organization=self.org,
            employee=emp,
            data_source=self.src,
            external_assignment_id="ASG-AI-1",
            assignment_number="A-AI-1",
            assignment_status="ACTIVE",
            is_primary=True,
        )
        rule = ValidationRule.objects.create(
            organization=self.org,
            rule_code="VAL-004",
            name="Invalid Email",
            category=ValidationRule.Category.FORMAT,
            severity=ValidationRule.Severity.MEDIUM,
            target_field="email",
        )
        ValidationResult.objects.create(
            organization=self.org,
            data_source=self.src,
            employee=emp,
            rule=rule,
            employee_identifier="EMP-AI-1",
            severity="MEDIUM",
            field_name="email",
            actual_value="bad-email",
            error_description="Invalid email format.",
        )
        IntegrationExecution.objects.create(
            organization=self.org,
            data_source=self.src,
            status=IntegrationExecution.Status.FAILED,
            error_message="Sync timeout",
        )

        evidence = gather_investigation_evidence(self.org, "EMPLOYEE", "EMP-AI-1")
        self.assertEqual(len(evidence["employee_records"]), 1)
        self.assertEqual(len(evidence["assignment_records"]), 1)
        self.assertEqual(len(evidence["validation_results"]), 1)
        self.assertEqual(len(evidence["integration_executions"]), 1)

        # 1. Missing key -> AI_DISABLED deterministic fallback preserving evidence
        with override_settings(GEMINI_API_KEY=""):
            self.assertFalse(GeminiInvestigationService.is_enabled())
            res_disabled = GeminiInvestigationService.analyze_issue(
                title="No key check",
                context_data=evidence,
            )
            self.assertEqual(res_disabled["status"], AIInvestigation.Status.AI_DISABLED)
            self.assertEqual(res_disabled["model_used"], "deterministic-evidence-analyzer")
            self.assertIn("VAL:VAL-004:EMP-AI-1", res_disabled["evidence_references"])

        # 2. Valid structured Gemini JSON response -> COMPLETED
        structured_payload = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": (
                                    '{"issue_type": "INTEGRATION_FAILURE", '
                                    '"severity": "HIGH", '
                                    '"confidence": "HIGH", '
                                    '"investigation_summary": "Mocked structured summary.", '
                                    '"confirmed_facts": ["Execution failed with Sync timeout"], '
                                    '"possible_causes": ["Network latency"], '
                                    '"evidence_references": ["EXEC:Mock HRIS:1"], '
                                    '"recommended_actions": ["Retry sync"]}'
                                )
                            }
                        ]
                    }
                }
            ]
        }
        mock_ok = MagicMock(status_code=200)
        mock_ok.raise_for_status.return_value = None
        mock_ok.json.return_value = structured_payload

        with (
            override_settings(GEMINI_API_KEY="fake-test-key", GEMINI_MODEL="gemini-2.5-flash"),
            patch("apps.quality.ai_service.requests.post", return_value=mock_ok),
        ):
            self.assertTrue(GeminiInvestigationService.is_enabled())
            res_ok = GeminiInvestigationService.analyze_issue(
                title="Structured Gemini Check",
                context_data=evidence,
            )
            self.assertEqual(res_ok["status"], AIInvestigation.Status.COMPLETED)
            self.assertEqual(res_ok["model_used"], "gemini-2.5-flash")
            self.assertEqual(res_ok["investigation_summary"], "Mocked structured summary.")

        # 3. Missing required fields in valid JSON -> fallback with COMPLETED status
        incomplete_payload = {
            "candidates": [{"content": {"parts": [{"text": '{"severity": "HIGH"}'}]}}]
        }
        mock_incomplete = MagicMock(status_code=200)
        mock_incomplete.raise_for_status.return_value = None
        mock_incomplete.json.return_value = incomplete_payload

        with (
            override_settings(GEMINI_API_KEY="fake-test-key"),
            patch("apps.quality.ai_service.requests.post", return_value=mock_incomplete),
        ):
            res_incomplete = GeminiInvestigationService.analyze_issue(
                title="Incomplete JSON Check",
                context_data=evidence,
            )
            self.assertEqual(res_incomplete["status"], AIInvestigation.Status.COMPLETED)
            self.assertEqual(res_incomplete["model_used"], "deterministic-evidence-analyzer")
            self.assertIn("VAL:VAL-004:EMP-AI-1", res_incomplete["evidence_references"])

        # 4. Malformed JSON text -> fallback with FAILED status
        bad_json_payload = {"candidates": [{"content": {"parts": [{"text": "{not-valid-json"}]}}]}
        mock_bad_json = MagicMock(status_code=200)
        mock_bad_json.raise_for_status.return_value = None
        mock_bad_json.json.return_value = bad_json_payload

        with (
            override_settings(GEMINI_API_KEY="fake-test-key"),
            patch("apps.quality.ai_service.requests.post", return_value=mock_bad_json),
        ):
            res_bad_json = GeminiInvestigationService.analyze_issue(
                title="Malformed JSON Check",
                context_data=evidence,
            )
            self.assertEqual(res_bad_json["status"], AIInvestigation.Status.FAILED)
            self.assertEqual(res_bad_json["model_used"], "deterministic-evidence-analyzer")

        # 5. Network / SDK exception -> fallback without leaking API key
        with (
            override_settings(GEMINI_API_KEY="super-secret-gemini-key"),
            patch(
                "apps.quality.ai_service.requests.post",
                side_effect=requests.ConnectionError("super-secret-gemini-key unreachable"),
            ),
        ):
            res_err = GeminiInvestigationService.analyze_issue(
                title="Network Failure Check",
                context_data=evidence,
            )
            self.assertEqual(res_err["status"], AIInvestigation.Status.FAILED)
            self.assertNotIn("super-secret-gemini-key", res_err["investigation_summary"])
            self.assertNotIn("super-secret-gemini-key", res_err["technical_report_markdown"])
