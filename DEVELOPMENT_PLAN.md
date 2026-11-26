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

## Phase 3: Async Workers, Live Connectors & Production Hardening (Remaining)
- [ ] Celery + Redis background task queue for scheduled syncs, validation scans, and reconciliation jobs
- [ ] Live Oracle Fusion HCM integration verification against an authorized sandbox instance
- [ ] Full record ingestion mapping for `GenericRESTConnector` and `OracleFusionHCMConnector`
- [ ] PDF report generation and scheduled email/webhook alerting
- [ ] Production PostgreSQL + Docker Compose deployment manifests
