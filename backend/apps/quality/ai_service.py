"""
Gemini AI Investigation Service Layer (Day 3).

- Reads GEMINI_API_KEY and GEMINI_MODEL strictly from Django settings / environment.
- Never hardcodes or logs API keys.
- Never executes changes in external HR systems (strictly read-only analysis).
- Gathers structured evidence from Employee, Assignment, ValidationResult,
  ReconciliationResult, and IntegrationExecution records.
- Validates Gemini JSON responses and safely falls back to a deterministic
  evidence-based analyzer on missing key, network error, or malformed JSON.
"""

import json
import logging
from typing import Any

import requests
from django.conf import settings

from apps.employees.models import Assignment, Employee
from apps.integrations.models import IntegrationExecution
from apps.quality.models import ReconciliationResult, ValidationResult

logger = logging.getLogger(__name__)

VALID_SEVERITIES = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
VALID_CONFIDENCES = {"LOW", "MEDIUM", "HIGH"}
VALID_ISSUE_TYPES = {
    "SALARY_MISMATCH",
    "EMPLOYMENT_STATUS_MISMATCH",
    "MISSING_EMPLOYEE",
    "DUPLICATE_EMPLOYEE",
    "INVALID_EMPLOYEE_INFO",
    "EFFECTIVE_DATE_MISMATCH",
    "ASSIGNMENT_MISMATCH",
    "INTEGRATION_FAILURE",
    "GENERAL",
}


def gather_investigation_evidence(
    organization, target_type: str, target_id: str
) -> dict[str, Any]:
    """Collect structured, non-sensitive database evidence for AI or deterministic analysis."""
    ident = (target_id or "").strip()

    val_qs = ValidationResult.objects.filter(organization=organization).select_related(
        "rule", "data_source"
    )
    rec_qs = ReconciliationResult.objects.filter(organization=organization).select_related("job")
    emp_qs = Employee.objects.filter(organization=organization).select_related("data_source")
    asg_qs = Assignment.objects.filter(organization=organization).select_related(
        "employee", "data_source"
    )

    if ident:
        val_qs = val_qs.filter(employee_identifier__iexact=ident)
        rec_qs = rec_qs.filter(employee_identifier__iexact=ident)
        emp_qs = emp_qs.filter(employee_number__iexact=ident)
        asg_qs = asg_qs.filter(employee__employee_number__iexact=ident)

    validations = [
        {
            "ref": f"VAL:{v.rule.rule_code}:{v.employee_identifier}",
            "rule_code": v.rule.rule_code,
            "rule_name": v.rule.name,
            "severity": v.severity,
            "source": v.data_source.name,
            "field": v.field_name,
            "actual_value": v.actual_value,
            "description": v.error_description,
            "status": v.status,
        }
        for v in val_qs[:10]
    ]

    reconciliations = [
        {
            "ref": f"REC:{r.mismatch_type}:{r.employee_identifier}",
            "job": r.job.name,
            "mismatch_type": r.mismatch_type,
            "field": r.field_name,
            "source_a_value": r.source_a_value,
            "source_b_value": r.source_b_value,
            "severity": r.severity,
        }
        for r in rec_qs[:10]
    ]

    employees = [
        {
            "ref": f"EMP:{e.data_source.name}:{e.external_record_id}",
            "source": e.data_source.name,
            "person_id": e.external_record_id,
            "person_number": e.employee_number,
            "display_name": e.full_name,
            "employment_status": e.employment_status,
            "department": e.department,
            "hire_date": str(e.hire_date) if e.hire_date else None,
            "effective_date": str(e.effective_date) if e.effective_date else None,
            "salary_amount": str(e.salary_amount) if e.salary_amount is not None else None,
        }
        for e in emp_qs[:6]
    ]

    assignments = [
        {
            "ref": f"ASG:{a.data_source.name}:{a.external_assignment_id}",
            "source": a.data_source.name,
            "assignment_id": a.external_assignment_id,
            "assignment_number": a.assignment_number,
            "person_id": a.employee.external_record_id,
            "assignment_status": a.assignment_status,
            "department": a.department,
            "legal_employer": a.legal_employer,
            "effective_start_date": str(a.effective_start_date) if a.effective_start_date else None,
            "effective_end_date": str(a.effective_end_date) if a.effective_end_date else None,
            "is_primary": a.is_primary,
        }
        for a in asg_qs[:8]
    ]

    executions = [
        {
            "ref": f"EXEC:{ex.data_source.name}:{str(ex.id)[:8]}",
            "source": ex.data_source.name,
            "status": ex.status,
            "records_extracted": ex.records_extracted,
            "records_failed": ex.records_failed,
            "error_message": ex.error_message,
            "started_at": str(ex.started_at) if ex.started_at else None,
        }
        for ex in IntegrationExecution.objects.filter(organization=organization)
        .select_related("data_source")
        .order_by("-created_at")[:5]
    ]

    return {
        "target_type": target_type,
        "target_id": ident,
        "validation_results": validations,
        "reconciliation_mismatches": reconciliations,
        "employee_records": employees,
        "assignment_records": assignments,
        "integration_executions": executions,
    }


def _infer_issue_type(issue_type: str, evidence: dict[str, Any]) -> str:
    if issue_type in VALID_ISSUE_TYPES and issue_type != "GENERAL":
        return issue_type
    for r in evidence.get("reconciliation_mismatches", []):
        mt = r["mismatch_type"]
        if mt == "SALARY_MISMATCH":
            return "SALARY_MISMATCH"
        if mt == "STATUS_MISMATCH":
            return "EMPLOYMENT_STATUS_MISMATCH"
        if mt == "DATE_MISMATCH":
            return "EFFECTIVE_DATE_MISMATCH"
        if mt in ("MISSING_IN_SOURCE_A", "MISSING_IN_SOURCE_B"):
            return "MISSING_EMPLOYEE"
        if mt == "DUPLICATE_RECORD":
            return "DUPLICATE_EMPLOYEE"
    for v in evidence.get("validation_results", []):
        if v["rule_code"] == "VAL-002":
            return "DUPLICATE_EMPLOYEE"
        if v["rule_code"] == "VAL-010":
            return "ASSIGNMENT_MISMATCH"
        return "INVALID_EMPLOYEE_INFO"
    for ex in evidence.get("integration_executions", []):
        if ex["status"] in ("FAILED", "PARTIAL"):
            return "INTEGRATION_FAILURE"
    return "GENERAL"


def _deterministic_fallback(
    title: str,
    evidence: dict[str, Any],
    status: str,
    issue_type: str = "GENERAL",
) -> dict[str, Any]:
    """Generate structured, factual analysis strictly from observed database evidence."""
    confirmed: list[str] = []
    causes: list[str] = []
    actions: list[str] = []
    refs: list[str] = []
    highest_sev = "LOW"
    sev_rank = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}

    def _bump_sev(s: str):
        nonlocal highest_sev
        if sev_rank.get(s, 0) > sev_rank.get(highest_sev, 0):
            highest_sev = s

    for v in evidence.get("validation_results", []):
        refs.append(v["ref"])
        _bump_sev(v["severity"])
        confirmed.append(
            f"[{v['ref']}] {v['source']} failed {v['rule_code']} ({v['rule_name']}) on '{v['field']}': {v['description']}"
        )
        causes.append(
            f"Upstream payload from {v['source']} may be missing or misformatting '{v['field']}'."
        )
        actions.append(
            f"Inspect source mapping for '{v['field']}' in {v['source']} and re-run validation scan."
        )

    for r in evidence.get("reconciliation_mismatches", []):
        refs.append(r["ref"])
        _bump_sev(r["severity"])
        confirmed.append(
            f"[{r['ref']}] Reconciliation '{r['job']}' detected {r['mismatch_type']} on '{r['field']}' (Source A='{r['source_a_value']}', Source B='{r['source_b_value']}')."
        )
        causes.append(
            f"Sync latency or transformation rule divergence between systems for '{r['field']}'."
        )
        actions.append(
            f"Verify effective-dated sync filters and field transformation for '{r['field']}'."
        )

    for ex in evidence.get("integration_executions", []):
        if ex["status"] in ("FAILED", "PARTIAL"):
            refs.append(ex["ref"])
            _bump_sev("HIGH")
            confirmed.append(
                f"[{ex['ref']}] Execution for {ex['source']} ended with {ex['status']}: {ex['error_message'] or 'see execution logs'}."
            )
            causes.append(f"Connector run for {ex['source']} encountered an execution error.")
            actions.append(f"Review Monitoring logs for {ex['source']} and retry when ready.")

    if not confirmed:
        confirmed.append(
            "No matching validation failures, reconciliation mismatches, or failed executions were found in the organization scope."
        )
        actions.append(
            "Run a Validation Scan or Reconciliation Job to populate fresh diagnostic evidence."
        )
        confidence = "LOW"
    else:
        confidence = "HIGH" if len(refs) >= 2 else "MEDIUM"

    if not GeminiInvestigationService.is_enabled():
        actions.append(
            "Configure GEMINI_API_KEY in .env to enable LLM-assisted root cause synthesis."
        )

    resolved_type = _infer_issue_type(issue_type, evidence)
    summary = (
        f"Deterministic evidence analysis for '{title}' ({resolved_type}) identified "
        f"{len(confirmed)} confirmed fact(s) across {len(set(refs))} evidence reference(s)."
    )

    report = (
        f"### {title}\n\n"
        f"**Summary:** {summary}\n\n"
        f"**Confirmed Facts ({len(confirmed)}):**\n"
        + "\n".join(f"- {c}" for c in confirmed)
        + "\n\n**Possible Causes:**\n"
        + ("\n".join(f"- {c}" for c in dict.fromkeys(causes)) or "- None identified.")
        + "\n\n**Recommended Actions (Read-Only / Safe):**\n"
        + "\n".join(f"- {a}" for a in dict.fromkeys(actions))
    )

    return {
        "status": status,
        "model_used": "deterministic-evidence-analyzer",
        "investigation_summary": summary,
        "issue_type": resolved_type,
        "severity": highest_sev,
        "confirmed_facts": confirmed,
        "possible_causes": list(dict.fromkeys(causes)),
        "evidence_references": list(dict.fromkeys(refs)),
        "recommended_actions": list(dict.fromkeys(actions)),
        "confidence": confidence,
        "technical_report_markdown": report,
    }


def _validate_ai_payload(
    parsed: Any, fallback_issue_type: str
) -> dict[str, Any] | None:
    """Validate structured JSON returned by Gemini; return None if malformed."""
    if not isinstance(parsed, dict):
        return None
    required_lists = (
        "confirmed_facts",
        "possible_causes",
        "evidence_references",
        "recommended_actions",
    )
    for key in required_lists:
        if not isinstance(parsed.get(key), list) or not all(
            isinstance(x, str) for x in parsed[key]
        ):
            return None
    if not isinstance(parsed.get("investigation_summary"), str):
        return None

    severity = str(parsed.get("severity", "MEDIUM")).upper()
    if severity not in VALID_SEVERITIES:
        severity = "MEDIUM"

    confidence = str(parsed.get("confidence", "MEDIUM")).upper()
    if confidence not in VALID_CONFIDENCES:
        confidence = "MEDIUM"

    issue_type = str(parsed.get("issue_type", fallback_issue_type)).upper()
    if issue_type not in VALID_ISSUE_TYPES:
        issue_type = fallback_issue_type

    return {
        "investigation_summary": parsed["investigation_summary"].strip(),
        "issue_type": issue_type,
        "severity": severity,
        "confirmed_facts": parsed["confirmed_facts"],
        "possible_causes": parsed["possible_causes"],
        "evidence_references": parsed["evidence_references"],
        "recommended_actions": parsed["recommended_actions"],
        "confidence": confidence,
    }


class GeminiInvestigationService:
    """Dedicated service layer for optional Gemini-powered root cause analysis."""

    API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    @classmethod
    def is_enabled(cls) -> bool:
        return bool(getattr(settings, "GEMINI_API_KEY", "").strip())

    @classmethod
    def analyze_issue(
        cls,
        title: str,
        context_data: dict[str, Any],
        issue_type: str = "GENERAL",
    ) -> dict[str, Any]:
        api_key = getattr(settings, "GEMINI_API_KEY", "").strip()
        model = getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash").strip()

        if not api_key:
            return _deterministic_fallback(
                title, context_data, status="AI_DISABLED", issue_type=issue_type
            )

        system_prompt = (
            "You are an enterprise HR data integration architect. "
            "Analyze ONLY the provided JSON evidence. "
            "Never invent employee information or integration logs. "
            "Every item in confirmed_facts must reference an observed record or ref from the evidence. "
            "Never present possible_causes as confirmed_facts. "
            "Never recommend destructive actions or modifying Oracle HCM records automatically. "
            "Return valid JSON with exact keys: "
            "investigation_summary (str), issue_type (one of SALARY_MISMATCH, EMPLOYMENT_STATUS_MISMATCH, "
            "MISSING_EMPLOYEE, DUPLICATE_EMPLOYEE, INVALID_EMPLOYEE_INFO, EFFECTIVE_DATE_MISMATCH, "
            "ASSIGNMENT_MISMATCH, INTEGRATION_FAILURE, GENERAL), "
            "severity (CRITICAL|HIGH|MEDIUM|LOW), confirmed_facts (list[str]), "
            "possible_causes (list[str]), evidence_references (list[str]), "
            "recommended_actions (list[str]), confidence (LOW|MEDIUM|HIGH)."
        )

        user_prompt = (
            f"Issue Title: {title}\nRequested Issue Type: {issue_type}\n\n"
            f"Observed Evidence JSON:\n{json.dumps(context_data, default=str, indent=2)}"
        )

        url = f"{cls.API_BASE}/{model}:generateContent"
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}],
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.1,
            },
        }

        try:
            resp = requests.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
                timeout=20,
            )
            resp.raise_for_status()
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
            validated = _validate_ai_payload(parsed, issue_type)
            if validated is None:
                logger.warning("Gemini returned malformed JSON structure; using fallback.")
                return _deterministic_fallback(
                    title, context_data, status="COMPLETED", issue_type=issue_type
                )

            report = (
                f"### {title}\n\n"
                f"**Summary:** {validated['investigation_summary']}\n\n"
                f"**Confirmed Facts:**\n"
                + "\n".join(f"- {f}" for f in validated["confirmed_facts"])
                + "\n\n**Possible Causes:**\n"
                + "\n".join(f"- {c}" for c in validated["possible_causes"])
                + "\n\n**Recommended Actions:**\n"
                + "\n".join(f"- {a}" for a in validated["recommended_actions"])
            )

            return {
                "status": "COMPLETED",
                "model_used": model,
                **validated,
                "technical_report_markdown": report,
            }
        except Exception as exc:
            logger.warning("Gemini investigation fallback triggered: %s", exc.__class__.__name__)
            return _deterministic_fallback(
                title, context_data, status="FAILED", issue_type=issue_type
            )
