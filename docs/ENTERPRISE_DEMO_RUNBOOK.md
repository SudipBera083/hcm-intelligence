# Enterprise Synthetic HR Demo Runbook

This runbook explains how to safely generate, inspect, and reset the 20,000-employee synthetic enterprise HR demonstration (`Northstar Global Enterprises`).

---

## 1. Prerequisites & Safety Defaults

Run from `backend/` with your virtual environment activated and safe local environment variables:

```powershell
cd backend
$env:DJANGO_SECRET_KEY="local-demo-secret"
$env:DB_ENGINE="sqlite"
$env:ORACLE_HCM_ALLOW_LIVE="false"
$env:GEMINI_API_KEY=""
```

Ensure database migrations are applied:

```powershell
python manage.py migrate
```

---

## 2. Dry-Run Preview (No Database Writes)

Preview the deterministic source counts, seeded anomaly distribution, generation time, and peak memory before writing to the database:

```powershell
python manage.py generate_enterprise_demo --employees 20000 --seed 42 --dry-run
```

---

## 3. Generate the Full 20,000-Employee Demo

```powershell
python manage.py generate_enterprise_demo --employees 20000 --seed 42
```

This command:
1. Creates the isolated synthetic organization `Northstar Global Enterprises` (`northstar-global-enterprises`) and demo admin user (`demo_northstar_global_enterpr`).
2. Registers `Northstar Oracle Fusion HCM (Synthetic)` and `Northstar Global HRIS (Synthetic)`.
3. Normalizes and bulk-ingests ~39,800 employee records and ~39,400 assignment records in 2,000-record chunks, recording `IntegrationExecution` rows.
4. Evaluates all 18 `ValidationRule` definitions (`VAL-001`..`VAL-018`).
5. Runs Identity Resolution and Reconciliation across both sources.
6. Creates 3 evidence-backed `AIInvestigation` records using deterministic fallback.

Re-running the command with the same `--seed` is idempotent and does not duplicate employees, assignments, or AI investigations.

---

## 4. Safe Reset

Resetting deletes **only** the synthetic demo organization (`industry="SYNTHETIC_ENTERPRISE_DEMO"`) and requires explicit `--confirm-reset`:

```powershell
python manage.py generate_enterprise_demo --reset --confirm-reset
```
