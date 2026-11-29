"""
HRIS Connector Abstraction Layer.

Provides a uniform interface for testing connections and extracting normalized
employee & assignment records from:
- Mock HRIS connectors (for local development and testing)
- Generic REST API connectors
- Oracle Fusion HCM (read-only, credentials strictly from environment variables,
  live authentication disabled unless <PREFIX>_ALLOW_LIVE=true)
"""

import os
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import requests
from django.db import transaction
from django.utils import timezone

from apps.employees.models import Assignment, Employee

from .models import AuditLog, DataSource


@dataclass
class ConnectionTestResult:
    success: bool
    status: str
    message: str
    details: dict[str, Any]


@dataclass
class ExtractionResult:
    success: bool
    employees: list[dict[str, Any]] = field(default_factory=list)
    assignments: list[dict[str, Any]] = field(default_factory=list)
    pages_fetched: int = 0
    error_message: str = ""
    mode: str = "connector"


@dataclass
class SyncCounts:
    extracted: int = 0
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    failed: int = 0
    assignments_skipped: int = 0


class BaseConnector:
    def test_connection(self, data_source: DataSource) -> ConnectionTestResult:
        raise NotImplementedError

    def extract_records(self, data_source: DataSource) -> ExtractionResult:
        return ExtractionResult(success=True, mode="no-op")


class MockHRISConnector(BaseConnector):
    """Deterministic mock HRIS connector for development and validation testing."""

    def test_connection(self, data_source: DataSource) -> ConnectionTestResult:
        return ConnectionTestResult(
            success=True,
            status=DataSource.ConnectionStatus.CONNECTED,
            message=f"Mock HRIS connector '{data_source.name}' responded with synthetic dataset.",
            details={"mode": "mock", "latency_ms": 12},
        )

    def extract_records(self, data_source: DataSource) -> ExtractionResult:
        cfg = data_source.config_json or {}
        raw_employees = cfg.get("mock_employees") or []
        raw_assignments = cfg.get("mock_assignments") or []
        if not raw_employees and not raw_assignments:
            return ExtractionResult(success=True, mode="no-op")

        def _parse_date(val: Any) -> date | None:
            if isinstance(val, date):
                return val
            if isinstance(val, str) and val.strip():
                return date.fromisoformat(val.strip())
            return None

        normalized: list[dict[str, Any]] = []
        for idx, rec in enumerate(raw_employees, start=1):
            salary_raw = rec.get("salary_amount")
            salary_amount = (
                Decimal(str(salary_raw)) if salary_raw not in (None, "") else None
            )

            first_name = str(rec.get("first_name", ""))
            last_name = str(rec.get("last_name", ""))
            full_name = str(
                rec.get("full_name") or f"{first_name} {last_name}".strip()
            )
            normalized.append(
                {
                    "external_record_id": str(
                        rec.get("external_record_id") or f"MOCK-{idx}"
                    ),
                    "employee_number": str(
                        rec.get("employee_number") or f"EMP-MOCK-{idx}"
                    ),
                    "first_name": first_name,
                    "last_name": last_name,
                    "full_name": full_name,
                    "email": str(rec.get("email", "")),
                    "employment_status": str(
                        rec.get("employment_status", "ACTIVE")
                    ),
                    "hire_date": _parse_date(rec.get("hire_date")),
                    "effective_date": _parse_date(rec.get("effective_date")),
                    "department": str(rec.get("department", "")),
                    "salary_amount": salary_amount,
                    "salary_currency": str(rec.get("salary_currency", "USD")),
                }
            )

        normalized_assignments: list[dict[str, Any]] = []
        for idx, asg in enumerate(raw_assignments, start=1):
            normalized_assignments.append(
                {
                    "external_assignment_id": str(
                        asg.get("external_assignment_id") or f"MOCK-ASG-{idx}"
                    ),
                    "employee_external_id": str(asg.get("employee_external_id", "")),
                    "assignment_number": str(
                        asg.get("assignment_number") or f"ASG-MOCK-{idx}"
                    ),
                    "assignment_status": str(asg.get("assignment_status", "ACTIVE")),
                    "job_title": str(asg.get("job_title", "")),
                    "department": str(asg.get("department", "")),
                    "legal_employer": str(asg.get("legal_employer", "")),
                    "location": str(asg.get("location", "")),
                    "manager_employee_number": str(
                        asg.get("manager_employee_number", "")
                    ),
                    "effective_start_date": _parse_date(
                        asg.get("effective_start_date")
                    ),
                    "effective_end_date": _parse_date(asg.get("effective_end_date")),
                    "is_primary": bool(asg.get("is_primary", True)),
                }
            )

        return ExtractionResult(
            success=True,
            employees=normalized,
            assignments=normalized_assignments,
            pages_fetched=1,
            mode="mock_hris",
        )


class GenericRESTConnector(BaseConnector):
    """Generic read-only REST API connector."""

    def test_connection(self, data_source: DataSource) -> ConnectionTestResult:
        if not data_source.base_url:
            return ConnectionTestResult(
                success=False,
                status=DataSource.ConnectionStatus.UNCONFIGURED,
                message="Base URL is not configured for this Generic REST source.",
                details={},
            )

        health_path = data_source.config_json.get("health_endpoint", "")
        target_url = f"{data_source.base_url.rstrip('/')}/{health_path.lstrip('/')}".rstrip("/")

        try:
            response = requests.get(target_url, timeout=5)
            if response.ok:
                return ConnectionTestResult(
                    success=True,
                    status=DataSource.ConnectionStatus.CONNECTED,
                    message=f"REST endpoint returned HTTP {response.status_code}.",
                    details={"status_code": response.status_code},
                )
            return ConnectionTestResult(
                success=False,
                status=DataSource.ConnectionStatus.ERROR,
                message=f"REST endpoint returned HTTP {response.status_code}.",
                details={"status_code": response.status_code},
            )
        except requests.RequestException as exc:
            return ConnectionTestResult(
                success=False,
                status=DataSource.ConnectionStatus.ERROR,
                message=f"Connection error: {exc.__class__.__name__}",
                details={},
            )


def _parse_iso_date(val: Any) -> date | None:
    if not val or not isinstance(val, str):
        return None
    try:
        return date.fromisoformat(val[:10])
    except ValueError:
        return None


def _build_mock_oracle_pages() -> list[dict[str, Any]]:
    """Deterministic paginated Oracle Fusion HCM-style mock payloads for dev/testing."""
    return [
        {
            "items": [
                {
                    "PersonId": "ORA-3001",
                    "PersonNumber": "EMP-3001",
                    "FirstName": "Elena",
                    "LastName": "Rostova",
                    "DisplayName": "Elena Rostova",
                    "WorkEmail": "elena.rostova@example.test",
                    "HireDate": "2022-04-11",
                    "EffectiveStartDate": "2024-01-01",
                    "DepartmentName": "Platform Engineering",
                    "AssignmentStatus": "ACTIVE",
                    "SalaryAmount": "148000.00",
                    "CurrencyCode": "USD",
                    "assignments": [
                        {
                            "AssignmentId": "ORA-ASG-3001",
                            "AssignmentNumber": "E3001-1",
                            "AssignmentStatus": "ACTIVE",
                            "JobTitle": "Staff Integration Engineer",
                            "DepartmentName": "Platform Engineering",
                            "LegalEntityName": "Acme US Inc.",
                            "LocationName": "Austin, TX",
                            "EffectiveStartDate": "2022-04-11",
                            "EffectiveEndDate": "4712-12-31",
                            "PrimaryFlag": True,
                        },
                        {
                            "AssignmentId": "ORA-ASG-3001-2",
                            "AssignmentNumber": "E3001-2",
                            "AssignmentStatus": "ACTIVE",
                            "JobTitle": "Security Guild Lead",
                            "DepartmentName": "Security",
                            "LegalEntityName": "Acme US Inc.",
                            "LocationName": "Austin, TX",
                            "EffectiveStartDate": "2024-01-01",
                            "EffectiveEndDate": None,
                            "PrimaryFlag": False,
                        },
                    ],
                }
            ],
            "count": 1,
            "hasMore": True,
            "limit": 1,
            "offset": 0,
        },
        {
            "items": [
                {
                    "PersonId": "ORA-3002",
                    "PersonNumber": "EMP-3002",
                    "FirstName": "Devon",
                    "LastName": "Mercer",
                    "DisplayName": "Devon Mercer",
                    "WorkEmail": "devon.mercer@example.test",
                    "HireDate": "2023-09-01",
                    "EffectiveStartDate": "2024-03-15",
                    "DepartmentName": "People Analytics",
                    "AssignmentStatus": "ACTIVE",
                    "SalaryAmount": "132000.00",
                    "CurrencyCode": "USD",
                    "assignments": [
                        {
                            "AssignmentId": "ORA-ASG-3002",
                            "AssignmentNumber": "E3002-1",
                            "AssignmentStatus": "ACTIVE",
                            "JobTitle": "HR Data Architect",
                            "DepartmentName": "People Analytics",
                            "LegalEntityName": "Acme US Inc.",
                            "LocationName": "Remote",
                            "EffectiveStartDate": "2023-09-01",
                            "EffectiveEndDate": None,
                            "PrimaryFlag": True,
                        }
                    ],
                }
            ],
            "count": 1,
            "hasMore": False,
            "limit": 1,
            "offset": 1,
        },
    ]


class OracleFusionHCMConnector(BaseConnector):
    """
    Read-only Oracle Fusion HCM REST API connector.

    - Credentials are read exclusively from environment variables (<PREFIX>_BASE_URL,
      <PREFIX>_USERNAME, <PREFIX>_PASSWORD).
    - Live authentication is blocked unless <PREFIX>_ALLOW_LIVE=true is explicitly set.
    - Supports mocked Oracle REST responses (config_json={"mock_mode": true}) for
      development and testing without live credentials.
    - Never performs destructive actions or logs/exposes credentials.
    """

    DEFAULT_WORKERS_PATH = "/hcmRestApi/resources/11.13.18.05/workers"

    def _get_env_config(self, data_source: DataSource) -> tuple[str, str, str, str, bool]:
        prefix = (data_source.credential_env_prefix or "ORACLE_HCM").strip().upper()
        base_url = os.getenv(f"{prefix}_BASE_URL", data_source.base_url or "").strip()
        username = os.getenv(f"{prefix}_USERNAME", "").strip()
        password = os.getenv(f"{prefix}_PASSWORD", "").strip()
        allow_live = os.getenv(f"{prefix}_ALLOW_LIVE", "false").strip().lower() in (
            "true",
            "1",
            "yes",
        )
        return prefix, base_url, username, password, allow_live

    def test_connection(self, data_source: DataSource) -> ConnectionTestResult:
        if (data_source.config_json or {}).get("mock_mode"):
            return ConnectionTestResult(
                success=True,
                status=DataSource.ConnectionStatus.CONNECTED,
                message=f"Oracle Fusion HCM '{data_source.name}' connected in mocked REST mode.",
                details={"mode": "mock_oracle_rest", "read_only": True},
            )

        prefix, base_url, username, password, allow_live = self._get_env_config(data_source)

        if not allow_live:
            return ConnectionTestResult(
                success=False,
                status=DataSource.ConnectionStatus.UNCONFIGURED,
                message=(
                    f"Live Oracle authentication is disabled ({prefix}_ALLOW_LIVE is not true). "
                    "Use mocked mode for development or enable live mode once authorized."
                ),
                details={"env_prefix": prefix, "allow_live": False},
            )

        if not base_url or not username or not password:
            return ConnectionTestResult(
                success=False,
                status=DataSource.ConnectionStatus.UNCONFIGURED,
                message=(
                    f"Oracle Fusion HCM environment variables ({prefix}_BASE_URL, "
                    f"{prefix}_USERNAME, {prefix}_PASSWORD) are not configured."
                ),
                details={"env_prefix": prefix, "configured": False},
            )

        try:
            workers_path = (data_source.config_json or {}).get(
                "workers_endpoint", self.DEFAULT_WORKERS_PATH
            )
            url = f"{base_url.rstrip('/')}/{workers_path.lstrip('/')}"
            response = requests.get(
                url,
                auth=(username, password),
                params={"limit": 1, "offset": 0},
                timeout=8,
                headers={"Accept": "application/json"},
            )
            if response.ok:
                return ConnectionTestResult(
                    success=True,
                    status=DataSource.ConnectionStatus.CONNECTED,
                    message=f"Oracle Fusion HCM endpoint responded with HTTP {response.status_code}.",
                    details={"status_code": response.status_code, "read_only": True},
                )
            return ConnectionTestResult(
                success=False,
                status=DataSource.ConnectionStatus.ERROR,
                message=f"Oracle Fusion HCM endpoint returned HTTP {response.status_code}.",
                details={"status_code": response.status_code},
            )
        except requests.RequestException as exc:
            return ConnectionTestResult(
                success=False,
                status=DataSource.ConnectionStatus.ERROR,
                message=f"Oracle connection error: {exc.__class__.__name__}",
                details={},
            )

    def _normalize_page_items(
        self, items: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        employees: list[dict[str, Any]] = []
        assignments: list[dict[str, Any]] = []

        for raw in items:
            ext_id = str(raw.get("PersonId") or raw.get("external_record_id") or "")
            if not ext_id:
                continue
            emp_num = str(raw.get("PersonNumber") or "")
            fn = str(raw.get("FirstName") or "")
            ln = str(raw.get("LastName") or "")
            full = str(raw.get("DisplayName") or f"{fn} {ln}".strip())
            sal_raw = raw.get("SalaryAmount")
            salary = Decimal(str(sal_raw)) if sal_raw not in (None, "") else None

            employees.append(
                {
                    "external_record_id": ext_id,
                    "employee_number": emp_num,
                    "first_name": fn,
                    "last_name": ln,
                    "full_name": full,
                    "email": str(raw.get("WorkEmail") or ""),
                    "employment_status": str(raw.get("AssignmentStatus") or ""),
                    "hire_date": _parse_iso_date(raw.get("HireDate")),
                    "effective_date": _parse_iso_date(raw.get("EffectiveStartDate")),
                    "department": str(raw.get("DepartmentName") or ""),
                    "salary_amount": salary,
                    "salary_currency": str(raw.get("CurrencyCode") or "USD"),
                }
            )

            for asg in raw.get("assignments") or []:
                asg_ext_id = str(asg.get("AssignmentId") or "")
                if not asg_ext_id:
                    continue
                assignments.append(
                    {
                        "employee_external_id": ext_id,
                        "external_assignment_id": asg_ext_id,
                        "assignment_number": str(asg.get("AssignmentNumber") or ""),
                        "assignment_status": str(asg.get("AssignmentStatus") or ""),
                        "job_title": str(asg.get("JobTitle") or ""),
                        "department": str(asg.get("DepartmentName") or ""),
                        "legal_employer": str(asg.get("LegalEntityName") or asg.get("LegalEmployer") or ""),
                        "location": str(asg.get("LocationName") or ""),
                        "effective_start_date": _parse_iso_date(asg.get("EffectiveStartDate")),
                        "effective_end_date": _parse_iso_date(asg.get("EffectiveEndDate")),
                        "is_primary": bool(asg.get("PrimaryFlag", True)),
                    }
                )

        return employees, assignments

    def extract_records(self, data_source: DataSource) -> ExtractionResult:
        """
        Extract paginated employee and assignment records from Oracle Fusion HCM
        (or deterministic mocked Oracle REST pages when mock_mode=True).
        """
        cfg = data_source.config_json or {}
        if cfg.get("mock_mode"):
            all_emps: list[dict[str, Any]] = []
            all_asgs: list[dict[str, Any]] = []
            pages = _build_mock_oracle_pages()
            for page in pages:
                emps, asgs = self._normalize_page_items(page.get("items", []))
                all_emps.extend(emps)
                all_asgs.extend(asgs)
            return ExtractionResult(
                success=True,
                employees=all_emps,
                assignments=all_asgs,
                pages_fetched=len(pages),
                mode="mock_oracle_rest",
            )

        prefix, base_url, username, password, allow_live = self._get_env_config(data_source)
        if not allow_live:
            return ExtractionResult(
                success=False,
                error_message=(
                    f"Live Oracle authentication is disabled ({prefix}_ALLOW_LIVE is not true)."
                ),
                mode="disabled",
            )
        if not base_url or not username or not password:
            return ExtractionResult(
                success=False,
                error_message=f"Oracle environment variables for prefix '{prefix}' are incomplete.",
                mode="unconfigured",
            )

        workers_path = cfg.get("workers_endpoint", self.DEFAULT_WORKERS_PATH)
        url = f"{base_url.rstrip('/')}/{workers_path.lstrip('/')}"
        page_size = int(cfg.get("page_size", 25))
        max_pages = int(cfg.get("max_pages", 20))

        all_emps = []
        all_asgs = []
        offset = 0
        pages_fetched = 0

        try:
            while pages_fetched < max_pages:
                resp = requests.get(
                    url,
                    auth=(username, password),
                    params={"limit": page_size, "offset": offset},
                    timeout=10,
                    headers={"Accept": "application/json"},
                )
                if resp.status_code in (401, 403):
                    return ExtractionResult(
                        success=False,
                        pages_fetched=pages_fetched,
                        error_message=f"Oracle authentication/authorization failed (HTTP {resp.status_code}).",
                        mode="live_oracle_rest",
                    )
                if not resp.ok:
                    return ExtractionResult(
                        success=False,
                        pages_fetched=pages_fetched,
                        error_message=f"Oracle REST API returned HTTP {resp.status_code}.",
                        mode="live_oracle_rest",
                    )

                payload = resp.json()
                items = payload.get("items", [])
                emps, asgs = self._normalize_page_items(items)
                all_emps.extend(emps)
                all_asgs.extend(asgs)
                pages_fetched += 1

                if not payload.get("hasMore", False) or not items:
                    break
                offset += page_size

            return ExtractionResult(
                success=True,
                employees=all_emps,
                assignments=all_asgs,
                pages_fetched=pages_fetched,
                mode="live_oracle_rest",
            )
        except requests.RequestException as exc:
            return ExtractionResult(
                success=False,
                pages_fetched=pages_fetched,
                error_message=f"Oracle REST request failed: {exc.__class__.__name__}",
                mode="live_oracle_rest",
            )


@transaction.atomic
def ingest_extracted_records(
    organization, data_source: DataSource, extraction: ExtractionResult
) -> SyncCounts:
    """
    Idempotently upsert extracted Employee and Assignment payloads.

    Detects created, updated, and unchanged employee records without creating
    duplicates or automatically terminating/deleting employees absent from a batch.
    """
    now = timezone.now()
    emp_by_ext: dict[str, Employee] = {}
    counts = SyncCounts(extracted=len(extraction.employees))

    compare_fields = (
        "employee_number",
        "first_name",
        "last_name",
        "full_name",
        "email",
        "employment_status",
        "hire_date",
        "effective_date",
        "department",
        "salary_amount",
        "salary_currency",
    )

    for item in extraction.employees:
        ext_id = item["external_record_id"]
        existing = Employee.objects.filter(
            organization=organization,
            data_source=data_source,
            external_record_id=ext_id,
        ).first()

        if existing is None:
            emp = Employee.objects.create(
                organization=organization,
                data_source=data_source,
                external_record_id=ext_id,
                synced_at=now,
                **{f: item[f] for f in compare_fields},
            )
            counts.created += 1
        else:
            changed = any(getattr(existing, f) != item[f] for f in compare_fields)
            if changed:
                for f in compare_fields:
                    setattr(existing, f, item[f])
                existing.synced_at = now
                existing.save()
                counts.updated += 1
            else:
                counts.unchanged += 1
            emp = existing

        emp_by_ext[ext_id] = emp

    missing_emp_ext_ids = {
        asg_item["employee_external_id"]
        for asg_item in extraction.assignments
        if asg_item.get("employee_external_id")
        and asg_item["employee_external_id"] not in emp_by_ext
    }
    if missing_emp_ext_ids:
        # Tenant- and data-source-scoped fallback lookup for standalone assignment batches
        for existing_emp in Employee.objects.filter(
            organization=organization,
            data_source=data_source,
            external_record_id__in=missing_emp_ext_ids,
        ):
            emp_by_ext[existing_emp.external_record_id] = existing_emp

    skipped_assignment_refs: list[str] = []
    for asg_item in extraction.assignments:
        emp = emp_by_ext.get(asg_item["employee_external_id"])
        if not emp:
            counts.assignments_skipped += 1
            skipped_assignment_refs.append(
                str(asg_item.get("employee_external_id") or asg_item.get("external_assignment_id"))
            )
            continue
        Assignment.objects.update_or_create(
            organization=organization,
            data_source=data_source,
            external_assignment_id=asg_item["external_assignment_id"],
            defaults={
                "employee": emp,
                "assignment_number": asg_item["assignment_number"],
                "assignment_status": asg_item["assignment_status"],
                "job_title": asg_item["job_title"],
                "department": asg_item["department"],
                "legal_employer": asg_item.get("legal_employer", ""),
                "location": asg_item["location"],
                "manager_employee_number": asg_item.get("manager_employee_number", ""),
                "effective_start_date": asg_item["effective_start_date"],
                "effective_end_date": asg_item.get("effective_end_date"),
                "is_primary": asg_item["is_primary"],
            },
        )

    if skipped_assignment_refs:
        AuditLog.objects.create(
            organization=organization,
            action="ASSIGNMENT_INGESTION_SKIPPED",
            resource_type="DataSource",
            resource_id=str(data_source.id),
            details_json={
                "skipped_count": counts.assignments_skipped,
                "missing_employee_external_ids": skipped_assignment_refs[:20],
            },
        )

    return counts


class UnsupportedConnectorError(ValueError):
    """Raised when a DataSource specifies an unsupported connector source_type."""


def get_connector(source_type: str) -> BaseConnector:
    mapping: dict[str, BaseConnector] = {
        DataSource.SourceType.MOCK_HRIS: MockHRISConnector(),
        DataSource.SourceType.GENERIC_REST: GenericRESTConnector(),
        DataSource.SourceType.ORACLE_FUSION_HCM: OracleFusionHCMConnector(),
    }
    connector = mapping.get(source_type)
    if connector is None:
        raise UnsupportedConnectorError(
            f"Unsupported connector source_type '{source_type}'."
        )
    return connector
