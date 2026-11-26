"""
HRIS Connector Abstraction Layer.

Provides a uniform interface for testing connections and reading records from:
- Mock HRIS connectors (for local development and testing)
- Generic REST API connectors
- Oracle Fusion HCM (read-only, credentials strictly from environment variables)
"""

import os
from dataclasses import dataclass
from typing import Any

import requests

from .models import DataSource


@dataclass
class ConnectionTestResult:
    success: bool
    status: str
    message: str
    details: dict[str, Any]


class BaseConnector:
    def test_connection(self, data_source: DataSource) -> ConnectionTestResult:
        raise NotImplementedError


class MockHRISConnector(BaseConnector):
    """Deterministic mock HRIS connector for development and validation testing."""

    def test_connection(self, data_source: DataSource) -> ConnectionTestResult:
        return ConnectionTestResult(
            success=True,
            status=DataSource.ConnectionStatus.CONNECTED,
            message=f"Mock HRIS connector '{data_source.name}' responded with synthetic dataset.",
            details={"mode": "mock", "latency_ms": 12},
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


class OracleFusionHCMConnector(BaseConnector):
    """
    Read-only Oracle Fusion HCM connector.

    Credentials are read exclusively from environment variables.
    Never performs destructive actions on Oracle HCM.
    """

    def test_connection(self, data_source: DataSource) -> ConnectionTestResult:
        prefix = (data_source.credential_env_prefix or "ORACLE_HCM").strip().upper()
        base_url = os.getenv(f"{prefix}_BASE_URL", data_source.base_url or "").strip()
        username = os.getenv(f"{prefix}_USERNAME", "").strip()
        password = os.getenv(f"{prefix}_PASSWORD", "").strip()

        if not base_url or not username or not password:
            return ConnectionTestResult(
                success=False,
                status=DataSource.ConnectionStatus.UNCONFIGURED,
                message=(
                    f"Oracle Fusion HCM environment variables ({prefix}_BASE_URL, "
                    f"{prefix}_USERNAME, {prefix}_PASSWORD) are not configured. "
                    "Connection has not been tested against a live Oracle instance."
                ),
                details={"env_prefix": prefix, "configured": False},
            )

        # Safe read-only check against user-provided base_url if configured
        try:
            response = requests.get(
                base_url,
                auth=(username, password),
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


def get_connector(source_type: str) -> BaseConnector:
    mapping: dict[str, BaseConnector] = {
        DataSource.SourceType.MOCK_HRIS: MockHRISConnector(),
        DataSource.SourceType.GENERIC_REST: GenericRESTConnector(),
        DataSource.SourceType.ORACLE_FUSION_HCM: OracleFusionHCMConnector(),
    }
    return mapping.get(source_type, GenericRESTConnector())
