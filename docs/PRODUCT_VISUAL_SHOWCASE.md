# HCM Intelligence — Visual Product Showcase

All screenshots below are genuine Playwright captures (`1440×900` viewport) from the local **Northstar Global Enterprises** synthetic demonstration.

---

## 1. System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript SPA<br/>(Vite + Tailwind + Recharts)"] -->|JWT Bearer + Axios| API["Django REST API<br/>(DRF + SimpleJWT + drf-spectacular)"]
    API --> Tenant["OrganizationScopedMixin + RBAC"]
    Tenant --> Conn["Source Connectors<br/>(MockHRIS / Oracle Mock)"]
    Conn --> Norm["Normalization<br/>(Employee + Effective-Dated Assignment)"]
    Norm --> IDMatch["Identity Matching<br/>(EmployeeMatch)"]
    Norm --> Val["Validation Engine<br/>(VAL-001..VAL-018)"]
    IDMatch --> Recon["Reconciliation Engine<br/>(ReconciliationJob + ReconciliationResult)"]
    Val --> Inv["AI Investigation<br/>(Evidence Gatherer + Deterministic Fallback / Gemini)"]
    Recon --> Inv
    Conn --> Mon["Monitoring & AuditLog<br/>(IntegrationExecution + BackgroundTaskRun)"]
    Val --> Rep["Reporting<br/>(CSV Sanitizer + ReportLab PDF)"]
    Recon --> Rep
    API --> PG[("PostgreSQL 16 / SQLite Dev")]
    API --> Redis[("Redis 7 Broker & Cache")]
    Redis --> Worker["Celery Workers"]
    Beat["Celery Beat"] --> Redis
    Worker --> Conn
    Worker --> PG
```

---

## 2. Executive Dashboard (`/dashboard`)

![Executive Dashboard](screenshots/executive-dashboard.png)

- **What is shown:** The `SYNTHETIC ENTERPRISE DEMO` banner for **Northstar Global Enterprises**, overall 4-pillar quality score, integration health cards, `EmployeeMatch` reconciliation summary, and recent AI investigations.
- **Problem addressed:** Executives and HRIS leaders lack a single view showing whether HR data is trustworthy across systems.
- **Technical capability:** `DashboardSummaryView` (`apps/quality/views/dashboard.py`) aggregates tenant-scoped `DataSource`, `ValidationResult`, `ReconciliationResult`, `IntegrationExecution`, and `scoring_engine.py` metrics.
- **What to observe:** Clear separation between `EmployeeMatch` outcomes and granular field discrepancies, plus transparent synthetic-demo labeling.

---

## 3. Guided Demo Center (`/demo`)

![Guided Demo Center](screenshots/demo-center.png)

- **What is shown:** The 6-stage interactive evaluation workflow (Data Sources -> Synchronization -> Validation -> Reconciliation -> AI Investigation -> Executive PDF Report).
- **Problem addressed:** External evaluators should be able to test the complete intelligence pipeline in the browser without running CLI commands or touching DB records.
- **Technical capability:** `DemoWorkflowStatusView` (`apps/quality/views/demo.py`) computes persisted stage states from `DataSource`, `IntegrationExecution`, `BackgroundTaskRun`, `ValidationResult`, `ReconciliationJob`, `AIInvestigation`, and `AuditLog`.
- **What to observe:** Confirmation-guarded `Sync Now`, 3s controlled polling, 1-click investigation launch, and end-to-end state progression.

---

## 4. Data Validation (`/validation`)

![Data Validation](screenshots/validation-results.png)

- **What is shown:** Filterable validation failures across `VAL-001` through `VAL-018` with severity badges (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`), affected fields, and triage status.
- **Problem addressed:** Silent HR defects (negative salaries, invalid emails, post-termination `ACTIVE` records, missing assignments) go undetected until payroll fails.
- **Technical capability:** `validation_engine.py`, `validation_rules.py`, and `validation_context.py` evaluate 18 deterministic rules against normalized `Employee` and `Assignment` records.
- **What to observe:** Rule codes (`VAL-001`–`VAL-018`), severity breakdown, and `OPEN`/`RESOLVED` status transitions.

---

## 5. Cross-System Reconciliation (`/reconciliation`)

![Cross-System Reconciliation](screenshots/reconciliation-results.png)

- **What is shown:** Source A vs. Source B reconciliation job summary, `EmployeeMatch` outcome counts, and field-level discrepancy rows (`SALARY_MISMATCH`, `STATUS_MISMATCH`, `MISSING_IN_SOURCE_B`).
- **Problem addressed:** Naive diff scripts double-count multi-field mismatches as multiple broken employees and lack persistent triage.
- **Technical capability:** `identity_resolution.py` + `reconciliation_engine.py` enforce two-tier counting (`EmployeeMatch` vs. `ReconciliationResult`).
- **What to observe:** Side-by-side Source A vs. Source B values, mismatch categories, and drill-down filters.

---

## 6. AI Investigation (`/investigations`)

![AI Investigation](screenshots/ai-investigation.png)

- **What is shown:** Persisted root-cause investigation with confirmed database evidence, hypothesis/cause breakdown, and recommended remediation actions.
- **Problem addressed:** Engineers waste hours correlating employee rows, validation errors, reconciliation diffs, and integration logs manually.
- **Technical capability:** `GeminiInvestigationService` (`apps/quality/ai_service.py`) gathers confirmed PostgreSQL/SQLite facts first and falls back deterministically (`deterministic-evidence-analyzer`) when `GEMINI_API_KEY=""`.
- **What to observe:** Explicit `"Deterministic Fallback (No Live LLM)"` execution labeling and verifiable DB-backed evidence rather than ungrounded LLM prose.
