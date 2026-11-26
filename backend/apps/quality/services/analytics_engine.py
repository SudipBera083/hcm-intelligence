"""
Enterprise Analytics, Drift Detection, SLA Monitoring, Root Cause & Risk Scoring Engine (Day 5).

All metrics are computed strictly from actual database records within the
authenticated organization's scope. Supports date-range and data-source filtering.
"""

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from django.db.models import Avg, Count, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.employees.models import Employee
from apps.integrations.models import DataSource, IntegrationExecution
from apps.quality.models import (
    DataDriftRecord,
    DataQualitySnapshot,
    EmployeeMatch,
    IntegrationSLAPolicy,
    ReconciliationJob,
    ReconciliationResult,
    ValidationResult,
    ValidationRule,
)
from apps.quality.services.scoring_engine import calculate_quality_scores

SEVERITY_RISK_WEIGHTS = {
    "CRITICAL": 40,
    "HIGH": 28,
    "MEDIUM": 16,
    "LOW": 8,
}


def record_quality_snapshot(organization) -> DataQualitySnapshot:
    """Persist a point-in-time DataQualitySnapshot for historical trend charts."""
    scores = calculate_quality_scores(organization)
    total_employees = Employee.objects.filter(organization=organization).count()
    open_failures = ValidationResult.objects.filter(
        organization=organization, status=ValidationResult.Status.OPEN
    ).count()
    open_mismatches = ReconciliationResult.objects.filter(
        organization=organization,
        resolution_status__in=[
            ReconciliationResult.ResolutionStatus.OPEN,
            ReconciliationResult.ResolutionStatus.INVESTIGATING,
        ],
    ).count()
    return DataQualitySnapshot.objects.create(
        organization=organization,
        overall_score=scores["overall_score"],
        completeness=scores["completeness"],
        validity=scores["validity"],
        uniqueness=scores["uniqueness"],
        consistency=scores["consistency"],
        total_employees=total_employees,
        open_failures=open_failures,
        open_mismatches=open_mismatches,
    )


def sync_drift_from_reconciliation(job: ReconciliationJob) -> dict[str, int]:
    """
    Update historical DataDriftRecord entries from a completed ReconciliationJob.
    - Increments occurrence_count and marks RECURRING if seen >= 2 times.
    - Marks previously open drift records as RESOLVED if no longer present in the job.
    - Never assumes a missing record means an employee was terminated.
    """
    now = timezone.now()
    org = job.organization
    results = list(ReconciliationResult.objects.filter(job=job))

    active_keys: set[tuple[str, str]] = set()
    existing_map: dict[tuple[str, str], DataDriftRecord] = {
        (d.employee_identifier, d.affected_field): d
        for d in DataDriftRecord.objects.filter(
            organization=org, source_a=job.source_a, source_b=job.source_b
        )
    }

    to_create: list[DataDriftRecord] = []
    to_update: list[DataDriftRecord] = []
    seen_create_keys: set[tuple[str, str]] = set()
    seen_update_ids: set[Any] = set()

    for res in results:
        field_name = res.field_name or "employee_number"
        key = (res.employee_identifier, field_name)
        active_keys.add(key)

        drift = existing_map.get(key)
        if drift is None:
            if key in seen_create_keys:
                continue
            seen_create_keys.add(key)
            to_create.append(
                DataDriftRecord(
                    organization=org,
                    source_a=job.source_a,
                    source_b=job.source_b,
                    employee_identifier=res.employee_identifier,
                    affected_field=field_name,
                    mismatch_type=res.mismatch_type,
                    first_detected_at=now,
                    last_detected_at=now,
                    occurrence_count=1,
                    status=DataDriftRecord.Status.OPEN,
                    severity=res.severity,
                    latest_source_a_value=res.source_a_value,
                    latest_source_b_value=res.source_b_value,
                )
            )
        else:
            drift.occurrence_count += 1
            drift.last_detected_at = now
            drift.resolved_at = None
            drift.mismatch_type = res.mismatch_type
            drift.severity = res.severity
            drift.latest_source_a_value = res.source_a_value
            drift.latest_source_b_value = res.source_b_value
            drift.status = (
                DataDriftRecord.Status.RECURRING
                if drift.occurrence_count >= 2
                else DataDriftRecord.Status.OPEN
            )
            if drift.id not in seen_update_ids:
                seen_update_ids.add(drift.id)
                to_update.append(drift)

    if to_create:
        DataDriftRecord.objects.bulk_create(to_create, batch_size=1000)
    if to_update:
        DataDriftRecord.objects.bulk_update(
            to_update,
            fields=[
                "occurrence_count",
                "last_detected_at",
                "resolved_at",
                "mismatch_type",
                "severity",
                "latest_source_a_value",
                "latest_source_b_value",
                "status",
                "updated_at",
            ],
            batch_size=1000,
        )

    # Mark previously OPEN/RECURRING drift records for this source pair as RESOLVED if absent now
    to_resolve_ids = [
        d.id
        for key, d in existing_map.items()
        if d.status in (DataDriftRecord.Status.OPEN, DataDriftRecord.Status.RECURRING)
        and key not in active_keys
    ]
    resolved_count = 0
    if to_resolve_ids:
        resolved_count = DataDriftRecord.objects.filter(id__in=to_resolve_ids).update(
            status=DataDriftRecord.Status.RESOLVED,
            resolved_at=now,
            updated_at=now,
        )

    return {
        "created": len(to_create),
        "recurring": len(to_update),
        "resolved": resolved_count,
    }


def _parse_date_range(
    start_date: str | None, end_date: str | None
) -> tuple[datetime | None, datetime | None]:
    start_dt = None
    end_dt = None
    if start_date:
        try:
            d = datetime.strptime(start_date[:10], "%Y-%m-%d")
            start_dt = timezone.make_aware(d) if timezone.is_naive(d) else d
        except ValueError:
            pass
    if end_date:
        try:
            d = datetime.strptime(end_date[:10], "%Y-%m-%d") + timedelta(days=1)
            end_dt = timezone.make_aware(d) if timezone.is_naive(d) else d
        except ValueError:
            pass
    return start_dt, end_dt


def compute_data_quality_analytics(
    organization,
    data_source: DataSource | None = None,
    start_dt: datetime | None = None,
    end_dt: datetime | None = None,
) -> dict[str, Any]:
    """Module 1: Enterprise Data Quality Analytics from actual DB records."""
    emp_qs = Employee.objects.filter(organization=organization)
    val_qs = ValidationResult.objects.filter(organization=organization)
    rec_qs = ReconciliationResult.objects.filter(organization=organization)

    if data_source:
        emp_qs = emp_qs.filter(data_source=data_source)
        val_qs = val_qs.filter(data_source=data_source)
        rec_qs = rec_qs.filter(Q(job__source_a=data_source) | Q(job__source_b=data_source))
    if start_dt:
        val_qs = val_qs.filter(detected_at__gte=start_dt)
        rec_qs = rec_qs.filter(created_at__gte=start_dt)
    if end_dt:
        val_qs = val_qs.filter(detected_at__lt=end_dt)
        rec_qs = rec_qs.filter(created_at__lt=end_dt)

    total_employees = emp_qs.count()
    open_vals = val_qs.filter(status=ValidationResult.Status.OPEN)

    invalid_emp_ids = set(
        open_vals.exclude(employee_id__isnull=True).values_list("employee_id", flat=True)
    )
    invalid_employees = len(invalid_emp_ids)
    valid_employees = max(0, total_employees - invalid_employees)

    duplicate_employees = (
        open_vals.filter(rule__rule_code="VAL-002")
        .exclude(employee_id__isnull=True)
        .values("employee_id")
        .distinct()
        .count()
    )

    missing_qs = EmployeeMatch.objects.filter(
        organization=organization,
        match_type__in=[
            EmployeeMatch.MatchType.MISSING_IN_A,
            EmployeeMatch.MatchType.MISSING_IN_B,
        ],
    )
    if data_source:
        missing_qs = missing_qs.filter(
            Q(source_a=data_source) | Q(source_b=data_source)
        )
    missing_employees = missing_qs.count()

    total_validation_failures = open_vals.count()
    critical_validation_failures = open_vals.filter(
        severity=ValidationRule.Severity.CRITICAL
    ).count()

    open_reconciliation_mismatches = rec_qs.filter(
        resolution_status__in=[
            ReconciliationResult.ResolutionStatus.OPEN,
            ReconciliationResult.ResolutionStatus.INVESTIGATING,
        ]
    ).count()
    resolved_reconciliation_mismatches = rec_qs.filter(
        resolution_status=ReconciliationResult.ResolutionStatus.RESOLVED
    ).count()

    scores = calculate_quality_scores(organization)

    return {
        "total_employees": total_employees,
        "valid_employees": valid_employees,
        "invalid_employees": invalid_employees,
        "duplicate_employees": duplicate_employees,
        "missing_employees": missing_employees,
        "total_validation_failures": total_validation_failures,
        "critical_validation_failures": critical_validation_failures,
        "open_reconciliation_mismatches": open_reconciliation_mismatches,
        "resolved_reconciliation_mismatches": resolved_reconciliation_mismatches,
        "quality_score": scores,
    }


def compute_integration_analytics(
    organization,
    data_source: DataSource | None = None,
    start_dt: datetime | None = None,
    end_dt: datetime | None = None,
) -> dict[str, Any]:
    """Module 3: Integration Analytics from actual IntegrationExecution records."""
    qs = IntegrationExecution.objects.filter(organization=organization)
    if data_source:
        qs = qs.filter(data_source=data_source)
    if start_dt:
        qs = qs.filter(created_at__gte=start_dt)
    if end_dt:
        qs = qs.filter(created_at__lt=end_dt)

    total = qs.count()
    successful = qs.filter(status=IntegrationExecution.Status.SUCCESS).count()
    failed = qs.filter(status=IntegrationExecution.Status.FAILED).count()
    partial = qs.filter(status=IntegrationExecution.Status.PARTIAL).count()
    retried = qs.filter(retry_count__gt=0).count()

    agg = qs.aggregate(
        avg_dur=Avg("duration_ms"),
        proc=Sum("records_processed"),
        fail_rec=Sum("records_failed"),
    )

    success_pct = round((successful / total) * 100.0, 1) if total > 0 else 100.0
    failure_freq = round((failed / total) * 100.0, 1) if total > 0 else 0.0
    retry_freq = round((retried / total) * 100.0, 1) if total > 0 else 0.0

    trend_rows = (
        qs.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(
            total=Count("id"),
            success=Count("id", filter=Q(status=IntegrationExecution.Status.SUCCESS)),
            failed=Count("id", filter=Q(status=IntegrationExecution.Status.FAILED)),
        )
        .order_by("day")
    )
    success_trend = [
        {
            "date": str(row["day"]),
            "total": row["total"],
            "success": row["success"],
            "failed": row["failed"],
            "success_rate": round((row["success"] / row["total"]) * 100.0, 1)
            if row["total"]
            else 100.0,
        }
        for row in trend_rows
    ]

    return {
        "total_executions": total,
        "successful_executions": successful,
        "failed_executions": failed,
        "partial_executions": partial,
        "success_percentage": success_pct,
        "avg_duration_ms": round(agg["avg_dur"] or 0.0, 1),
        "failure_frequency_pct": failure_freq,
        "retry_frequency_pct": retry_freq,
        "records_processed": agg["proc"] or 0,
        "records_failed": agg["fail_rec"] or 0,
        "success_trend": success_trend,
    }


def compute_sla_monitoring(
    organization, data_source: DataSource | None = None
) -> dict[str, Any]:
    """Module 4: Evaluate configured IntegrationSLAPolicy vs observed performance."""
    policies = IntegrationSLAPolicy.objects.filter(
        organization=organization, is_active=True
    ).select_related("data_source")
    if data_source:
        policies = policies.filter(data_source=data_source)

    now = timezone.now()
    items = []
    compliant_count = 0

    for pol in policies:
        execs = IntegrationExecution.objects.filter(
            organization=organization, data_source=pol.data_source
        )
        total = execs.count()
        failed = execs.filter(status=IntegrationExecution.Status.FAILED).count()
        agg = execs.aggregate(avg_dur=Avg("duration_ms"), max_dur=Max("duration_ms"))
        observed_avg_dur = round(agg["avg_dur"] or 0.0, 1)
        observed_max_dur = agg["max_dur"] or 0
        observed_fail_rate = round((failed / total) * 100.0, 2) if total > 0 else 0.0

        last_ok = (
            execs.filter(status=IntegrationExecution.Status.SUCCESS)
            .order_by("-completed_at")
            .first()
        )
        last_ok_at = last_ok.completed_at if last_ok else None
        hours_since_ok = (
            round((now - last_ok_at).total_seconds() / 3600.0, 2)
            if last_ok_at
            else None
        )

        violations = []
        if observed_max_dur > pol.max_duration_ms:
            violations.append(
                f"Max duration {observed_max_dur}ms exceeds threshold {pol.max_duration_ms}ms"
            )
        if hours_since_ok is None or hours_since_ok > pol.max_sync_interval_hours:
            violations.append(
                f"Sync interval exceeded (max {pol.max_sync_interval_hours}h)"
            )
        if observed_fail_rate > float(pol.max_failure_rate_pct):
            violations.append(
                f"Failure rate {observed_fail_rate}% exceeds {pol.max_failure_rate_pct}%"
            )

        is_compliant = len(violations) == 0
        if is_compliant:
            compliant_count += 1

        items.append(
            {
                "policy_id": str(pol.id),
                "data_source": pol.data_source.name,
                "configured_thresholds": {
                    "max_duration_ms": pol.max_duration_ms,
                    "max_sync_interval_hours": pol.max_sync_interval_hours,
                    "max_failure_rate_pct": float(pol.max_failure_rate_pct),
                },
                "observed_performance": {
                    "avg_duration_ms": observed_avg_dur,
                    "max_duration_ms": observed_max_dur,
                    "failure_rate_pct": observed_fail_rate,
                    "last_successful_execution": last_ok_at,
                    "hours_since_last_success": hours_since_ok,
                },
                "is_compliant": is_compliant,
                "violations": violations,
            }
        )

    total_policies = len(items)
    compliance_pct = (
        round((compliant_count / total_policies) * 100.0, 1)
        if total_policies > 0
        else 100.0
    )

    return {
        "total_policies": total_policies,
        "compliant_policies": compliant_count,
        "sla_compliance_percentage": compliance_pct,
        "policies": items,
    }


def compute_root_cause_analytics(
    organization,
    data_source: DataSource | None = None,
    start_dt: datetime | None = None,
    end_dt: datetime | None = None,
) -> dict[str, Any]:
    """Module 5: Deterministic grouping of recurring validation & integration failures."""
    val_qs = ValidationResult.objects.filter(
        organization=organization, status=ValidationResult.Status.OPEN
    ).select_related("rule", "data_source")
    if data_source:
        val_qs = val_qs.filter(data_source=data_source)
    if start_dt:
        val_qs = val_qs.filter(detected_at__gte=start_dt)
    if end_dt:
        val_qs = val_qs.filter(detected_at__lt=end_dt)

    by_category = list(
        val_qs.values("rule__category")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    by_rule = list(
        val_qs.values("rule__rule_code", "rule__name", "severity")
        .annotate(count=Count("id"))
        .order_by("-count")[:10]
    )
    by_source = list(
        val_qs.values("data_source__name")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    by_field = list(
        val_qs.values("field_name")
        .annotate(count=Count("id"))
        .order_by("-count")[:10]
    )

    return {
        "by_category": [
            {"category": r["rule__category"], "count": r["count"]} for r in by_category
        ],
        "by_rule": [
            {
                "rule_code": r["rule__rule_code"],
                "rule_name": r["rule__name"],
                "severity": r["severity"],
                "count": r["count"],
            }
            for r in by_rule
        ],
        "by_source": [
            {"data_source": r["data_source__name"], "count": r["count"]}
            for r in by_source
        ],
        "by_field": [
            {"field_name": r["field_name"] or "unknown", "count": r["count"]}
            for r in by_field
        ],
    }


def compute_risk_prioritization(
    organization, integration_failure_rate_pct: float = 0.0
) -> list[dict[str, Any]]:
    """
    Module 6: Transparent, deterministic risk scoring (0-100) for open/recurring drift.
    Formula:
      - Severity (max 40): CRITICAL=40, HIGH=28, MEDIUM=16, LOW=8
      - Unresolved duration (max 20): min(20, days_unresolved * 2)
      - Recurrence (max 20): min(20, occurrence_count * 5)
      - Integration failure context (max 20): min(20, round(failure_rate_pct * 0.4))
    """
    now = timezone.now()
    drifts = DataDriftRecord.objects.filter(
        organization=organization,
        status__in=[DataDriftRecord.Status.OPEN, DataDriftRecord.Status.RECURRING],
    ).select_related("source_a", "source_b")

    scored: list[dict[str, Any]] = []
    for d in drifts:
        sev_pts = SEVERITY_RISK_WEIGHTS.get(d.severity, 16)
        days_open = max(0, (now - d.first_detected_at).days)
        dur_pts = min(20, days_open * 2)
        occ_pts = min(20, d.occurrence_count * 5)
        fail_pts = min(20, round(integration_failure_rate_pct * 0.4))
        total_score = sev_pts + dur_pts + occ_pts + fail_pts

        explanation = (
            f"Severity({d.severity}={sev_pts}) + Duration({days_open}d={dur_pts}) + "
            f"Occurrences(x{d.occurrence_count}={occ_pts}) + IntegrationFail({fail_pts})"
        )
        scored.append(
            {
                "id": str(d.id),
                "employee_identifier": d.employee_identifier,
                "affected_field": d.affected_field,
                "mismatch_type": d.mismatch_type,
                "sources": f"{d.source_a.name} vs {d.source_b.name}",
                "status": d.status,
                "severity": d.severity,
                "occurrence_count": d.occurrence_count,
                "risk_score": total_score,
                "score_explanation": explanation,
            }
        )

    scored.sort(key=lambda x: x["risk_score"], reverse=True)
    return scored[:20]


def get_executive_analytics(
    organization,
    data_source_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Aggregate all Day 5 analytics modules for the Executive Analytics dashboard."""
    ds = None
    if data_source_id:
        ds = DataSource.objects.filter(
            id=data_source_id, organization=organization
        ).first()

    start_dt, end_dt = _parse_date_range(start_date, end_date)
    dq = compute_data_quality_analytics(organization, ds, start_dt, end_dt)
    integ = compute_integration_analytics(organization, ds, start_dt, end_dt)
    sla = compute_sla_monitoring(organization, ds)
    root_causes = compute_root_cause_analytics(organization, ds, start_dt, end_dt)
    risks = compute_risk_prioritization(
        organization, integration_failure_rate_pct=integ["failure_frequency_pct"]
    )

    snap_qs = DataQualitySnapshot.objects.filter(organization=organization)
    if start_dt:
        snap_qs = snap_qs.filter(recorded_at__gte=start_dt)
    if end_dt:
        snap_qs = snap_qs.filter(recorded_at__lt=end_dt)

    quality_trend = [
        {
            "date": s.recorded_at.strftime("%Y-%m-%d %H:%M"),
            "overall_score": s.overall_score,
            "completeness": s.completeness,
            "validity": s.validity,
        }
        for s in snap_qs.order_by("recorded_at")[:30]
    ]

    return {
        "kpis": {
            "overall_data_quality_score": dq["quality_score"]["overall_score"],
            "integration_reliability_score": integ["success_percentage"],
            "open_critical_issues": dq["critical_validation_failures"],
            "unresolved_discrepancies": dq["open_reconciliation_mismatches"],
            "sla_compliance_percentage": sla["sla_compliance_percentage"],
        },
        "data_quality": dq,
        "integration_analytics": integ,
        "sla_monitoring": sla,
        "root_cause_analytics": root_causes,
        "highest_risk_discrepancies": risks,
        "historical_quality_trend": quality_trend,
    }
