# HCM Intelligence — System Architecture

> **Product Positioning:** HCM Intelligence is an AI-powered Enterprise HR Data Quality, Reconciliation & Integration Intelligence Platform. It is **not** an HRMS or payroll replacement; it operates as an intelligence and data-integrity control plane alongside enterprise HR systems.

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    Browser["Browser (React 19 + TypeScript + Vite + Tailwind)"] -->|HTTPS / JWT Bearer| API["Django REST Framework API"]
    API --> Auth["SimpleJWT + OrganizationScopedMixin + RBAC"]
    Auth --> Quality["apps.quality<br/>(Validation, Reconciliation, AI, Analytics, Demo, Reports)"]
    Auth --> Integrations["apps.integrations<br/>(DataSources, Connectors, Tasks, Webhooks, Monitoring)"]
    Auth --> Employees["apps.employees<br/>(Employee, Assignment, Enterprise Demo Engine)"]
    Quality --> DB[("PostgreSQL 16 / SQLite Dev")]
    Integrations --> DB
    Employees --> DB
    Integrations --> Redis[("Redis 7<br/>(Broker, Result Backend, Cache)")]
    Redis --> Workers["Celery Workers"]
    Beat["Celery Beat"] --> Redis
    Workers --> Connectors["Connector Layer<br/>(MockHRIS, GenericREST, OracleMock)"]
    Connectors -. "Gated: ORACLE_HCM_ALLOW_LIVE=false" .-> Oracle[("Oracle Fusion HCM")]
    Quality -. "Gated: GEMINI_API_KEY=''" .-> Gemini[("Google Gemini API")]
```

---

## 2. Frontend Architecture (`frontend/src/`)

- **Routing (`App.tsx`):** `BrowserRouter` with `ProtectedLayout` (JWT session check via `AuthContext`) and lazy-loaded route chunks: `/dashboard`, `/demo`, `/data-sources`, `/employees`, `/analytics`, `/validation`, `/reconciliation`, `/investigations`, `/monitoring`, `/reports`, plus `/login` and `*` (`NotFoundPage`).
- **API Client (`src/api/client.ts`):** Axios instance with `Authorization: Bearer <token>` injection, automatic single-flight refresh on `401` via `/api/v1/auth/refresh/`, and `auth-expired` event broadcast on refresh failure.
- **Health & Readiness Probes (`config/health.py`):** Anonymous `/api/health/` & `/api/health/live/` for lightweight process liveness, and `/api/health/ready/` verifying database connectivity and required Redis broker availability (`503` when degraded/unavailable).
- **Container & Migration Orchestration (`backend/Dockerfile`, `docker-compose.yml`, `.github/workflows/docker-build.yml`):** Multi-stage `python:3.12-slim` Gunicorn image running as non-root `appuser`, paired with a dedicated one-shot `migrate` service in Compose to eliminate multi-replica migration race conditions.
- **Domain API Modules (`src/api/`):** `auth.ts`, `employees.ts`, `integrations.ts`, `quality.ts`, `reports.ts`.
- **Hooks (`src/hooks/`):** `useAsyncQuery` (with `AbortController` cleanup and `keepPreviousData`) and `useAsyncMutation`.
- **Accessibility & UX:** Semantic `<nav aria-label="Main navigation">` with `NavLink` `aria-current="page"`, confirmation dialogs (`role="dialog"`, `aria-modal="true"`) on `/demo` mutating actions, dark/light theme support, and explicit empty/error/retry states.

---

## 3. Backend Application Boundaries (`backend/apps/`)

1. **`apps.accounts`**:
   - Custom `User` model (`ADMIN`, `ANALYST`, `VIEWER` roles) and `Organization` tenant model (`plan_tier`, `industry`).
   - `OrganizationScopedMixin` ensures every `ViewSet` filters querysets by `request.user.organization` and rejects unassigned users (`PermissionDenied` / `403`).
   - Role permissions: `IsAnalystOrAdminOrReadOnly`, `IsOrganizationAdminOrReadOnly`.
2. **`apps.employees`**:
   - Normalized `Employee` and effective-dated `Assignment` models (`legal_employer`, `is_primary`, `effective_start_date`, `effective_end_date`).
   - Management commands: `generate_enterprise_demo`, `generate_synthetic_data`, `seed_demo_data`.
3. **`apps.integrations`**:
   - `DataSource`, `IntegrationExecution`, `BackgroundTaskRun`, `SyncSchedule`, `WebhookEndpoint`, `WebhookDelivery`, `AuditLog`.
   - Modular task services (`apps/integrations/services/`): `task_dispatch.py`, `task_execution.py`, `task_retry.py`, `task_errors.py`, `task_recovery.py`, `task_monitoring.py`.
4. **`apps.quality`**:
   - `ValidationRule`, `ValidationResult`, `EmployeeMatch`, `ReconciliationJob`, `ReconciliationResult`, `AIInvestigation`, `DataQualitySnapshot`, `DataDriftRecord`, `IntegrationSLAPolicy`.
   - Modular views (`apps/quality/views/`): `dashboard.py`, `demo.py`, `validation.py`, `reconciliation.py`, `investigations.py`, `analytics.py`, `reports.py`.
   - Modular services (`apps/quality/services/`): `validation_engine.py`, `validation_rules.py`, `validation_context.py`, `validation_registry.py`, `validation_statistics.py`, `identity_resolution.py`, `reconciliation_engine.py`, `scoring_engine.py`, `analytics_engine.py`, `export_service.py`.

---

## 4. Core Data Flows

### 4.1 Employee Data Ingestion & Connector Safety

```mermaid
sequenceDiagram
    participant UI as Frontend (/data-sources or /demo)
    participant API as DataSourceViewSet.sync_async
    participant DB as BackgroundTaskRun (DB Lock)
    participant Worker as Celery Worker
    participant Conn as Connector Layer

    UI->>API: POST /api/v1/data-sources/{id}/sync-async/
    API->>DB: select_for_update() check idempotency_key="sync:{id}"
    alt Active task exists
        DB-->>API: Existing active task
        API-->>UI: 409 Conflict (duplicate_prevented=true)
    else No active task
        DB-->>API: Created PENDING BackgroundTaskRun
        API-->>UI: 202 Accepted
        Worker->>Conn: test_connection() + extract_records()
        Note over Conn: synthetic_demo=True preserves existing records<br/>ORACLE_HCM_ALLOW_LIVE=false blocks live Oracle auth
        Conn->>DB: Ingest normalized Employee & Assignment rows + IntegrationExecution
    end
```

### 4.2 Validation & Cross-System Reconciliation

```mermaid
flowchart LR
    Emp["Persisted Employees & Assignments"] --> Val["Validation Engine<br/>(VAL-001..VAL-018)"]
    Val --> VR["ValidationResult<br/>(OPEN / ACKNOWLEDGED / RESOLVED)"]
    Emp --> ID["Identity Resolution"]
    ID --> EM["EmployeeMatch<br/>(MATCHED, MISMATCHED, MISSING_A/B, DUPLICATE)"]
    EM --> Rec["Reconciliation Engine"]
    Rec --> RR["ReconciliationResult<br/>(Field-level findings)"]
    VR --> Score["4-Pillar Scoring Engine<br/>(Completeness 25%, Validity 30%, Uniqueness 20%, Consistency 25%)"]
    RR --> Score
```

### 4.3 Background Task Execution Lifecycle

```mermaid
stateDiagram-v2
    [*] --> PENDING: dispatch_background_task()
    PENDING --> RUNNING: Worker acquires task
    RUNNING --> COMPLETED: Sync succeeds
    RUNNING --> RETRYING: Transient error (retries < max_retries)
    RETRYING --> RUNNING: Exponential backoff retry
    RUNNING --> FAILED: Permanent error or max retries exceeded
    RUNNING --> FAILED: recover_stale_running_tasks()
```

### 4.4 Evidence-Backed AI Investigation

```mermaid
flowchart TD
    Req["POST /api/v1/investigations/"] --> Gather["gather_investigation_evidence()<br/>(Employee, Assignment, ValidationResult, ReconciliationResult)"]
    Gather --> Check{"GEMINI_API_KEY configured?"}
    Check -- "No (Default)" --> Fallback["Deterministic Evidence Analyzer<br/>model_used='deterministic-evidence-analyzer'"]
    Check -- "Yes" --> Gemini["Gemini API Call"]
    Gemini -- "Success & Valid JSON" --> SaveLLM["Save AIInvestigation<br/>(COMPLETED)"]
    Gemini -- "Network Error / Malformed JSON" --> Fallback
    Fallback --> SaveFB["Save AIInvestigation<br/>(FALLBACK_COMPLETED / AI_DISABLED)"]
```

---

## 5. Key Design Decisions & Tradeoffs

- **Two-Tier Reconciliation Counting:** `EmployeeMatch` tracks mutually exclusive employee-level outcomes (so `matched + mismatched + missing_a + missing_b + duplicate == total_compared`), while `ReconciliationResult` tracks granular field-level discrepancies (an employee can have multiple field mismatches).
- **Single-Tenant User Scoping (`OrganizationScopedMixin`):** Each user belongs to one `Organization`. This eliminates cross-tenant session switching bugs at the cost of requiring separate accounts per tenant.
- **Synchronous Validation/Reconciliation vs. Async Sync:** Connector ingestion uses Celery (`sync-async`), while validation scans (`run-scan`) and reconciliation jobs (`reconciliation-jobs/run`) currently run synchronously inside atomic DB transactions for immediate UI feedback; large-scale (>100k) deployments would benefit from moving them to Celery tasks.
- **Deterministic AI Fallback:** Ensures investigations always produce structured, evidence-referenced output without requiring external LLM availability or exposing credentials.
