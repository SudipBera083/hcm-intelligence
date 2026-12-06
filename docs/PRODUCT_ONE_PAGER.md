# HCM Intelligence — Product One-Pager

**Tagline:** *AI-powered Enterprise HR Data Quality, Reconciliation & Integration Intelligence Platform.*

## The Problem
Enterprises run employee and assignment data across multiple HRIS, payroll, and core HCM platforms. Silent sync failures and schema drift cause salary mismatches, ghost `ACTIVE` accounts, missing onboarding records, and hours of manual CSV reconciliation.

## What HCM Intelligence Does
HCM Intelligence sits **alongside** existing HR systems (never replacing Oracle Fusion HCM, Workday, or payroll) as an independent data-integrity control plane:
- **Ingest & Monitor:** Connector abstraction (`MockHRIS`, `OracleFusionHCMConnector` with `ORACLE_HCM_ALLOW_LIVE=false` safety gate) + Celery/Redis task orchestration with idempotency and retry classification.
- **Validate (`VAL-001`–`VAL-018`):** 18 configurable rules across completeness, format, business rules, consistency, and multi-assignment integrity.
- **Reconcile:** Cross-system `EmployeeMatch` identity resolution + field-level `ReconciliationResult` discrepancy detection.
- **Score & Report:** Weighted 4-pillar Data Quality Score (Completeness 25%, Validity 30%, Uniqueness 20%, Consistency 25%), Executive Analytics, CSV exports (formula-injection protected), and ReportLab PDF reports.
- **Investigate:** Evidence-backed root-cause synthesis with deterministic fallback (`deterministic-evidence-analyzer`) when no LLM key is configured.

## Technical Credibility Snapshot
- **152** backend tests (`95%` coverage) | **82** frontend tests (`TypeScript` strict) | **9/9** Playwright browser E2E journeys
- **0** known vulnerabilities (`pip-audit` & `npm audit`) | Multi-tenant `OrganizationScopedMixin` + rotating blacklisted JWTs
- **Reproducible Demo:** `/demo` guided 6-stage workflow powered by the synthetic **Northstar Global Enterprises** dataset
