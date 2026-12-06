# HCM Intelligence — Founder Introduction

**HCM Intelligence** is an independently architected and engineered **Enterprise HR Data Quality, Reconciliation & Integration Intelligence Platform**.

> **Independent Attribution:** I designed and built HCM Intelligence independently on my own time using synthetic **Northstar Global Enterprises** data (`@example.test`) only. It was **not** developed for Cognizant, any employer, or any client, and contains zero proprietary or customer HR data.

---

## Why I Built It
Working with enterprise Oracle Fusion HCM data structures (effective-dated `Worker -> Work Relationship -> Assignment -> Position` hierarchies, HCM Extracts, OTBI, and REST APIs), I repeatedly saw the same operational gap: integration tools move payloads between HR systems, yet teams still discover broken terminations, salary mismatches, and missing assignments days or weeks later in manual spreadsheets.

I built **HCM Intelligence** to test a dedicated, multi-tenant control-plane architecture for post-sync HR data integrity:
- **Normalized HR Schema:** `Employee` and effective-dated `Assignment` models.
- **18 Validation Rules (`VAL-001`–`VAL-018`) & 4-Pillar Scoring:** Completeness (25%), Validity (30%), Uniqueness (20%), Consistency (25%).
- **Two-Tier Reconciliation:** `EmployeeMatch` (employee-level parity) separated from `ReconciliationResult` (granular field diffs).
- **Evidence-First AI Investigation:** Queries confirmed DB facts first, calls Gemini only when `GEMINI_API_KEY` is configured, and falls back deterministically (`deterministic-evidence-analyzer`).
- **Safe-by-Default Evaluation:** `ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""`, DB-enforced Celery task idempotency (`409` on duplicates), CSV formula-injection neutralization, and ReportLab PDF reports.

---

## What I Am Looking For
- **Technical Feedback & Discovery:** Candid feedback from startup founders, CTOs, HR-tech engineers, and Oracle HCM practitioners on where cross-system reconciliation and quality scoring fit best.
- **Collaboration & Engineering Roles:** Founding Engineer, Backend Engineer, Integration Engineer, or Oracle HCM Technical Consultant opportunities where 0-to-1 systems engineering and enterprise HR domain depth create immediate leverage.

**Repository:** `https://github.com/SudipBera083/hcm-intelligence`  
**Quick Start:** `docs/FOUNDER_SHOWCASE.md` (3-min overview) | `docs/EXTERNAL_EVALUATOR_GUIDE.md` (10-min walkthrough)
