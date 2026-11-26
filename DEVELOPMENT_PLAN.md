# HCM Intelligence — Development Plan

## Phase 1: Foundation (Completed)
- [x] Backend project initialization (Django + DRF + JWT + OpenAPI/Swagger)
- [x] Normalized 12-model database schema with organization-level isolation
- [x] Authentication & organization registration endpoints
- [x] Connector abstraction (Mock HRIS, Generic REST, Oracle Fusion HCM env-var stub)
- [x] Synthetic employee dataset & intentional quality/reconciliation seed command
- [x] React + Vite + TypeScript + Tailwind CSS dashboard foundation
- [x] Sidebar navigation, dark/light theme, KPI cards, interactive charts

## Phase 2: Core Data Intelligence Engine (Completed)
- [x] Employee Identity Resolution (`EmployeeMatch`, exact ID matching, configurable field matching, intra-source duplicate detection, missing employee detection, confidence scoring, manual review status)
- [x] Configurable Validation Engine (`run_validation_scan` across required fields, email, salary, status, effective dates, duplicates, and assignments; on-demand scan & triage APIs/UI)
- [x] Cross-System Reconciliation Engine (`run_reconciliation` comparing salary, department, status, effective date, missing records, and duplicates; runnable from UI)
- [x] Transparent 4-Pillar Data Quality Scoring (Completeness, Validity, Uniqueness, Consistency)
- [x] AI Investigation Service with real DB evidence gathering + deterministic fallback when `GEMINI_API_KEY` is unset
- [x] Execution Monitoring (`sync` & `retry` endpoints tracking duration, processed/failed counts, retry count, and errors)
- [x] Real CSV Reporting Exports (Employees, Validations, Reconciliations, Executions)
- [x] Comprehensive unit & API tests for all Phase 2 engines and organization isolation

## Phase 3: AI Intelligence & Enterprise Synchronization (Completed)
- [x] Structured Gemini AI investigation engine (`investigation_summary`, `issue_type`, `severity`, `confirmed_facts`, `possible_causes`, `evidence_references`, `recommended_actions`, `confidence`) with JSON schema validation and deterministic fallback
- [x] Idempotent synchronization tracking `records_extracted`, `records_created`, `records_updated`, `records_unchanged`, `records_failed`, and `duration_ms` without duplicating or auto-deleting missing records
- [x] Multi-assignment & `legal_employer` support with effective-dated fields and credential-independent Oracle REST connector (`ORACLE_HCM_ALLOW_LIVE=false` safety gate + mocked REST pagination)
- [x] Updated React UI for AI Investigation, Monitoring, and Data Sources

## Phase 4: Enterprise Reliability & Observability (Completed)
- [x] Celery task architecture (`config/celery.py`) with 7 tracked tasks, retry policies, idempotency keys, and `BackgroundTaskRun` history
- [x] Optional Redis broker configuration (`CELERY_TASK_ALWAYS_EAGER=True` fallback for local dev without Redis)
- [x] Configurable `SyncSchedule` (`MANUAL`, `HOURLY`, `DAILY`, `WEEKLY`) with overlapping-job prevention
- [x] Outbound Webhook Engine (`WebhookEndpoint`, `WebhookDelivery`) with HMAC-SHA256 signing, timeouts, and retries
- [x] Real ReportLab PDF generation for all 5 executive/audit/investigation report types
- [x] Expanded Monitoring dashboard (running/pending/completed/failed tasks, retries, avg duration, critical alerts, Redis status)

## Phase 5: Enterprise Analytics & Intelligence (Completed)
- [x] Enterprise Data Quality Analytics (`total_employees`, valid/invalid/duplicate/missing counts, open/resolved mismatches)
- [x] Historical HR Data Drift Detection (`DataDriftRecord` tracking first/last detected, resolution timestamps, occurrence counts, recurring vs resolved)
- [x] Integration Analytics & Configurable SLA Monitoring (`IntegrationSLAPolicy` comparing configured thresholds vs observed duration, interval, and failure rate)
- [x] Deterministic Root Cause Grouping & Transparent Risk Prioritization (0–100 score with explicit formula breakdown)
- [x] Executive Analytics Dashboard (`ExecutiveAnalyticsPage` with date-range/source filters, trends, failure categories, and risk table)
- [x] Advanced Security Hardening: Webhook SSRF protection, secret rotation, and RBAC (`IsOrganizationAdminOrReadOnly`)

## Phase 6: Production Deployment & Live Sandbox Verification (Remaining)
- [ ] Live Oracle Fusion HCM integration verification against an authorized sandbox instance (when `ORACLE_HCM_ALLOW_LIVE=true` is safe to enable)
- [ ] Full record ingestion mapping for `GenericRESTConnector`
- [ ] Production PostgreSQL + Redis + Celery Worker + Celery Beat Docker Compose deployment manifests
- [x] Day 10 Distributed Task Architecture (DB-enforced active idempotency, Beat `SyncSchedule` dispatcher, worker health inspection, stale `RUNNING` task recovery)
