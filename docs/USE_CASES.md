# Enterprise Use Cases

HCM Intelligence is built for HR technology startups, HR data engineering teams, and enterprise integration architects.

## 1. Pre-Payroll & HRIS Migration Validation
Before running payroll or migrating from a legacy HRIS to a modern platform, teams run the **Validation Engine** to catch critical blockers such as missing employee IDs, negative salaries, missing hire dates, invalid employment statuses, and malformed email addresses.

## 2. Cross-System Drift Detection (Workday vs. BambooHR / Oracle)
When organizations operate multiple HR, payroll, or IT provisioning systems, records drift over time. The **Identity Resolution** and **Reconciliation Engine** detect:
- Terminated employees still marked `ACTIVE` in downstream systems.
- Compensation (`salary_amount`) discrepancies between core HR and payroll.
- Department naming mismatches and effective-date misalignments.
- Employees missing in one system or duplicated within a single source.

## 3. Root-Cause Triage with AI & Deterministic Evidence
Instead of manually correlating logs across multiple tables, engineers trigger an **AI Investigation** for an employee identifier. The platform gathers validation failures, reconciliation mismatches, employee snapshots, and integration execution errors, separating confirmed facts from possible causes.

## 4. Executive Data Quality Governance
The 4-pillar **Data Quality Score** (Completeness, Validity, Uniqueness, Consistency) and **CSV Exports** give engineering and compliance leaders measurable, auditable metrics over time.
