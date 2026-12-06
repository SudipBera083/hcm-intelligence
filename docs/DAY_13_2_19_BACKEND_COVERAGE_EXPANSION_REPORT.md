# Day 13.2.19 — Backend Coverage Expansion Report

**Date:** 2026-12-06  
**Project:** HCM Intelligence (`backend` + `.github/workflows/ci.yml`)  
**Safety Posture:** `ORACLE_HCM_ALLOW_LIVE=false`, `GEMINI_API_KEY=""` (all HTTP/AI calls mocked; isolated SQLite test database)

---

## 1. Baseline Coverage & Issues Found

At baseline inspection:
- **Test suite:** 123 tests discovered (119 passing, 3 errors in newly added test files due to incorrect `call_command` kwarg usage, wrong `_deterministic_fallback` key `confirmed_facts_json`, and non-existent `GeminiInvestigationService.investigate` method name; 1 skipped).
- **Overall backend coverage:** **92%** (3,108 statements, 248 missed).
- **Target module baseline coverage:**
  - `apps/employees/management/commands/generate_synthetic_data.py`: **97%** (87 stmts, 3 missed: lines 219, 233, 247)
  - `apps/employees/management/commands/seed_demo_data.py`: **100%** (52 stmts, 0 missed)
  - `apps/integrations/connectors.py`: **94%** (214 stmts, 12 missed: lines 57, 60, 83, 187-188, 382, 410, 455, 463, 496, 521-522)
  - `apps/quality/ai_service.py`: **90%** (143 stmts, 14 missed: lines 220-227, 280, 291, 293, 297, 301, 305, 391-392)
- **Formatting:** `apps/quality/tests_ai_service.py` failed `ruff format --check .`.

---

## 2. New & Fixed Tests

### Management Commands (`backend/apps/employees/tests_commands.py`)
- Fixed `test_generate_synthetic_data_rejects_invalid_arguments` to pass CLI flags (`--employees=not-an-int`, `--organizations=bad`, `--seed=xyz`) so `argparse` raises `CommandError`.
- Expanded `generate_synthetic_data` tests to cover uneven remainder distribution (`employees=7, organizations=2`), zero and negative counts (`employees=0`, `employees=-5`, `organizations=0`, `organizations=-2`), repeat execution refresh, non-synthetic org isolation, `--cleanup`, and scale-driven `ValidationResult` generation (`employees=150`).
- Expanded `seed_demo_data` tests to verify all seeded entities (Organization, User, DataSources, ValidationRules, Employees, ValidationResults, ReconciliationJob, IntegrationExecutions, AIInvestigation, AuditLogs), full idempotency on repeat runs, safe preservation of pre-existing `acme-hr-tech` / `demo` records, and `CommandError` on invalid CLI flags.

### Connectors (`backend/apps/integrations/tests_security_and_connectors.py`)
- Added `GenericRESTConnector.extract_records` no-op verification, `BaseConnector` abstract/default behavior, `UnsupportedConnectorError` via `get_connector("UNKNOWN_CONNECTOR")`, and `MockHRISConnector` `date` instance handling.
- Added comprehensive mocked `OracleFusionHCMConnector.extract_records` tests covering:
  - Live-mode safety gate (`ALLOW_LIVE=false` -> `mode="disabled"`) and missing credentials (`mode="unconfigured"`).
  - HTTP 401/403 authentication/authorization failures and HTTP 400/404/429/500/503 responses.
  - `requests.Timeout` and `requests.ConnectionError` with credential-sanitized error messages.
  - Invalid JSON responses (`requests.exceptions.JSONDecodeError`).
  - Paginated responses (`hasMore=True` followed by empty `items`), missing `PersonId` / `AssignmentId` skipping, and invalid ISO date fallback.

### AI Service (`backend/apps/quality/tests_ai_service.py`)
- Updated tests to call `GeminiInvestigationService.analyze_issue` with `override_settings(GEMINI_API_KEY=...)` and `gather_investigation_evidence`.
- Fixed `_deterministic_fallback` assertions (`confirmed_facts`, `evidence_references`) and covered `FAILED`/`PARTIAL` execution evidence.
- Added `_validate_ai_payload` tests for non-dict payloads, non-string list items, missing `investigation_summary`, and invalid `severity`/`confidence`/`issue_type` enum normalization.
- Covered missing API key (`AI_DISABLED`), valid structured Gemini JSON (`COMPLETED`), incomplete JSON structure fallback (`COMPLETED`), malformed JSON fallback (`FAILED`), and `requests.ConnectionError` fallback (`FAILED`) with secret sanitization verified.

---

## 3. Coverage Comparison

| Module | Baseline | Final | Missed |
| --- | ---: | ---: | ---: |
| `apps/employees/management/commands/generate_synthetic_data.py` | 97% | **100%** | 0 |
| `apps/employees/management/commands/seed_demo_data.py` | 100% | **100%** | 0 |
| `apps/integrations/connectors.py` | 94% | **100%** | 0 |
| `apps/quality/ai_service.py` | 90% | **100%** | 0 |
| **Overall Backend** | **92%** | **93%** | 219 / 3,108 |

---

## 4. CI Threshold Decision

- **Decision:** Raised `--fail-under=80` to `--fail-under=85` in `.github/workflows/ci.yml`.
- **Justification:** Overall backend coverage is **93%** (8 percentage points above 85%) with all 128 tests passing (127 passed, 1 skipped) and no weakened exclusions.

---

## 5. Validation Results

| Check | Result |
| --- | --- |
| `ruff check .` | Passed (`All checks passed!`) |
| `ruff format --check .` | Passed (`72 files already formatted`) |
| `python manage.py check` | Passed (`0 silenced`) |
| `python manage.py makemigrations --check --dry-run` | Passed (`No changes detected`) |
| `python -m coverage run manage.py test` | Passed (`Ran 128 tests`, `OK (skipped=1)`) |
| `python -m coverage report --fail-under=85` | Passed (**93%** total coverage) |
| Frontend `npm run lint` | Passed |
| Frontend `npm test -- --run` | Passed (13 files, 52 tests) |
| Frontend `npm run build` | Passed (`tsc && vite build`) |

---

## 6. Remaining Gaps

Non-target modules still account for the remaining 219 missed statements across `apps/integrations/views.py` (84%), `apps/quality/views.py` (83%), `apps/integrations/serializers.py` (87%), `apps/quality/services/analytics_engine.py` (89%), `apps/integrations/tasks.py` (91%), `apps/quality/services/validation_engine.py` (92%), and `config/settings.py` (87%). The 1 skipped test in the suite remains unchanged from baseline.
