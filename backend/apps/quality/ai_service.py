"""
AI Investigation Service Layer (Module 5).

- Reads GEMINI_API_KEY and GEMINI_MODEL strictly from Django settings / environment.
- Never hardcodes API keys or logs secrets.
- Never executes changes in external HR systems (strictly read-only analysis).
- Gathers real database evidence (validation results, reconciliation mismatches,
  integration executions, and employee record fields).
- Separates confirmed facts from possible causes.
- Provides a deterministic evidence-based fallback when AI is unavailable.
"""

import json
import logging
from typing import Any

import requests
from django.conf import settings

from apps.employees.models import Employee
from apps.integrations.models import IntegrationExecution
from apps.quality.models import ReconciliationResult, ValidationResult

logger = logging.getLogger(__name__)


def gather_investigation_evidence(
    organization, target_type: str, target_id: str
) -> dict[str, Any]:
    """Collect real, non-sensitive database evidence for AI or deterministic analysis."""
    ident = (target_id or "").strip()

    val_qs = ValidationResult.objects.filter(organization=organization).select_related(
        "rule", "data_source"
    )
    rec_qs = ReconciliationResult.objects.filter(organization=organization).select_related("job")
    emp_qs = Employee.objects.filter(organization=organization).select_related("data_source")

    if ident:
        val_qs = val_qs.filter(employee_identifier__iexact=ident)
        rec_qs = rec_qs.filter(employee_identifier__iexact=ident)
        emp_qs = emp_qs.filter(employee_number__iexact=ident)

    validations = [
        {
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
            "source": e.data_source.name,
            "employee_number": e.employee_number,
            "employment_status": e.employment_status,
            "department": e.department,
            "hire_date": str(e.hire_date) if e.hire_date else None,
            "effective_date": str(e.effective_date) if e.effective_date else None,
            "salary_amount": str(e.salary_amount) if e.salary_amount is not None else None,
        }
        for e in emp_qs[:5]
    ]

    executions = [
        {
            "source": ex.data_source.name,
            "status": ex.status,
            "records_processed": ex.records_processed,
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
        "employee_snapshots": employees,
        "recent_executions": executions,
    }


def _deterministic_fallback(
    title: str, evidence: dict[str, Any], status: str
) -> dict[str, Any]:
    """Generate structured, factual analysis strictly from observed database evidence."""
    confirmed: list[str] = []
    causes: list[str] = []
    actions: list[str] = []

    for v in evidence.get("validation_results", []):
        confirmed.append(
            f"[{v['severity']}] {v['source']} failed {v['rule_code']} ({v['rule_name']}) on field '{v['field']}': {v['description']}"
        )
        causes.append(
            f"Upstream payload from {v['source']} may be missing or misformatting '{v['field']}'."
        )
        actions.append(
            f"Review source mapping for '{v['field']}' in {v['source']} and re-run validation scan."
        )

    for r in evidence.get("reconciliation_mismatches", []):
        confirmed.append(
            f"Reconciliation '{r['job']}' detected {r['mismatch_type']} on '{r['field']}' (Source A='{r['source_a_value']}', Source B='{r['source_b_value']}')."
        )
        causes.append(
            f"Sync latency or transformation rule divergence between systems for '{r['field']}'."
        )
        actions.append(
            f"Verify effective-dated sync filters and field transformation for '{r['field']}'."
        )

    for ex in evidence.get("recent_executions", []):
        if ex["status"] in ("FAILED", "PARTIAL"):
            confirmed.append(
                f"Execution for {ex['source']} ended with {ex['status']}: {ex['error_message'] or 'see execution logs'}."
            )

    if not confirmed:
        confirmed.append(
            "No matching validation failures or reconciliation mismatches were found in the current organization scope."
        )
        actions.append(
            "Run a Validation Scan or Reconciliation Job to populate fresh diagnostic evidence."
        )

    if not GeminiInvestigationService.is_enabled():
        actions.append(
            "Configure GEMINI_API_KEY in .env to enable LLM-assisted root cause synthesis."
        )

    report = (
        f"### {title}\n\n"
        f"**Mode:** Deterministic Evidence Analyzer (`{status}`)\n\n"
        f"**Confirmed Facts ({len(confirmed)}):**\n"
        + "\n".join(f"- {c}" for c in confirmed)
        + "\n\n**Possible Causes:**\n"
        + ("\n".join(f"- {c}" for c in dict.fromkeys(causes)) or "- None identified.")
        + "\n\n**Recommended Actions:**\n"
        + "\n".join(f"- {a}" for a in dict.fromkeys(actions))
    )

    return {
        "status": status,
        "model_used": "deterministic-evidence-analyzer",
        "confirmed_facts": confirmed,
        "possible_causes": list(dict.fromkeys(causes)),
        "recommended_actions": list(dict.fromkeys(actions)),
        "technical_report_markdown": report,
    }


class GeminiInvestigationService:
    """Dedicated service layer for optional Gemini-powered root cause analysis."""

    API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

    @classmethod
    def is_enabled(cls) -> bool:
        return bool(getattr(settings, "GEMINI_API_KEY", "").strip())

    @classmethod
    def analyze_issue(
        cls, title: str, context_data: dict[str, Any]
    ) -> dict[str, Any]:
        api_key = getattr(settings, "GEMINI_API_KEY", "").strip()
        model = getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash").strip()

        if not api_key:
            return _deterministic_fallback(title, context_data, status="AI_DISABLED")

        system_prompt = (
            "You are an enterprise HR data integration architect. "
            "Analyze the provided HR data quality or reconciliation evidence. "
            "Strictly separate CONFIRMED FACTS (only what is directly observed in the JSON) "
            "from POSSIBLE CAUSES (hypotheses) and RECOMMENDED ACTIONS (read-only/safe next steps). "
            "Never invent missing information. Never claim to modify external HR systems. "
            "Return valid JSON with keys: confirmed_facts (list[str]), possible_causes (list[str]), "
            "recommended_actions (list[str]), technical_report_markdown (str)."
        )

        user_prompt = (
            f"Issue Title: {title}\n\nObserved Evidence JSON:\n"
            f"{json.dumps(context_data, default=str, indent=2)}"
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
                "temperature": 0.2,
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
            return {
                "status": "COMPLETED",
                "model_used": model,
                "confirmed_facts": parsed.get("confirmed_facts", []),
                "possible_causes": parsed.get("possible_causes", []),
                "recommended_actions": parsed.get("recommended_actions", []),
                "technical_report_markdown": parsed.get("technical_report_markdown", ""),
            }
        except Exception as exc:
            logger.warning("Gemini investigation failed: %s", exc.__class__.__name__)
            return _deterministic_fallback(title, context_data, status="FAILED")
