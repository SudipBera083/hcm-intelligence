# Database Schema

HCM Intelligence uses 13 normalized Django models with UUID primary keys, `created_at`/`updated_at` timestamps, composite indexes, unique constraints, and strict `organization_id` foreign-key isolation.

## Entity Summary

### Accounts (`apps.accounts`)
- **`Organization`**: Tenant root (`id`, `name`, `slug` unique, `industry`, `plan_tier`, `is_active`).
- **`User`**: Custom `AbstractUser` (`id`, `organization` FK, `role` [`ADMIN`, `ANALYST`, `VIEWER`], `job_title`).

### Integrations (`apps.integrations`)
- **`DataSource`**: Registered HRIS connector (`organization` FK, `name`, `source_type` [`ORACLE_FUSION_HCM`, `GENERIC_REST`, `MOCK_HRIS`], `base_url`, `auth_type`, `credential_env_prefix`, `config_json`, `connection_status`, `last_synced_at`). Unique on `(organization, name)`.
- **`IntegrationExecution`**: Connector run telemetry (`organization` FK, `data_source` FK, `status`, `started_at`, `completed_at`, `duration_ms`, `records_processed`, `records_failed`, `retry_count`, `error_message`).
- **`AuditLog`**: Immutable event log (`organization` FK, `actor` FK, `action`, `resource_type`, `resource_id`, `details_json`, `ip_address`).

### Employees (`apps.employees`)
- **`Employee`**: Normalized employee record (`organization` FK, `data_source` FK, `external_record_id`, `employee_number`, `first_name`, `last_name`, `full_name`, `email`, `employment_status`, `hire_date`, `effective_date`, `department`, `salary_amount`, `salary_currency`, `synced_at`). Unique on `(organization, data_source, external_record_id)`.
- **`Assignment`**: Position/assignment record (`organization` FK, `employee` FK, `data_source` FK, `external_assignment_id`, `assignment_number`, `assignment_status`, `job_title`, `department`, `location`, `effective_start_date`, `effective_end_date`, `is_primary`). Unique on `(organization, data_source, external_assignment_id)`.

### Data Quality & Intelligence (`apps.quality`)
- **`ValidationRule`**: Configurable rule (`organization` FK, `rule_code`, `name`, `category`, `severity`, `target_field`, `rule_config_json`, `is_active`). Unique on `(organization, rule_code)`.
- **`ValidationResult`**: Rule violation (`organization` FK, `data_source` FK, `employee` FK, `rule` FK, `employee_identifier`, `severity`, `error_description`, `field_name`, `actual_value`, `status`, `detected_at`).
- **`ReconciliationJob`**: Cross-system comparison run (`organization` FK, `name`, `source_a` FK, `source_b` FK, `status`, `total_compared`, `matched_count`, `mismatch_count`, `missing_in_a_count`, `missing_in_b_count`, `duplicate_count`).
- **`ReconciliationResult`**: Field-level discrepancy (`organization` FK, `job` FK, `employee_identifier`, `mismatch_type`, `field_name`, `source_a_value`, `source_b_value`, `severity`, `resolution_status`).
- **`EmployeeMatch`**: Identity resolution record (`organization` FK, `source_a` FK, `source_b` FK, `employee_a` FK, `employee_b` FK, `employee_identifier`, `match_type`, `confidence_score`, `matched_fields_json`, `review_status`).
- **`AIInvestigation`**: Investigation report (`organization` FK, `title`, `target_type`, `target_id`, `status`, `model_used`, `confirmed_facts_json`, `possible_causes_json`, `recommended_actions_json`, `technical_report_markdown`, `requested_by` FK).
