export interface Organization {
  id: string;
  name: string;
  slug: string;
  industry: string;
  plan_tier: string;
}

export interface User {
  id: string;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  role: string;
  job_title: string;
  organization: Organization;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface DashboardSummary {
  organization: {
    id: string;
    name: string;
    slug?: string;
    industry?: string;
    plan_tier: string;
    is_synthetic_demo?: boolean;
  };
  kpis: {
    total_employees: number;
    connected_sources: number;
    total_sources: number;
    validation_failures: number;
    critical_issues?: number;
    reconciliation_mismatches: number;
    pending_investigations?: number;
    data_quality_score: number;
    last_successful_sync_at?: string | null;
  };
  quality_breakdown?: {
    overall_score: number;
    completeness: number;
    validity: number;
    uniqueness: number;
    consistency: number;
    methodology: string;
  };
  validation_by_severity: Array<{ severity: string; count: number }>;
  mismatches_by_type: Array<{ type: string; count: number }>;
  latest_reconciliation?: {
    id: string;
    name: string;
    status: string;
    source_a_name: string;
    source_b_name: string;
    total_compared: number;
    matched_count: number;
    mismatch_count: number;
    missing_in_a_count: number;
    missing_in_b_count: number;
    duplicate_count: number;
    completed_at: string | null;
  } | null;
  integration_health: Array<{
    id: string;
    name: string;
    source_type: string;
    connection_status: string;
    last_synced_at: string | null;
    latest_execution_status: string | null;
    latest_execution_completed_at?: string | null;
    latest_records_processed: number;
    latest_error_message?: string;
  }>;
  recent_investigations?: Array<{
    id: string;
    title: string;
    target_id: string;
    issue_type: string;
    severity: string;
    confidence: string;
    status: string;
    model_used: string;
    investigation_summary: string;
    recommended_actions: string[];
    created_at: string;
  }>;
  quality_history?: Array<{
    recorded_at: string;
    overall_score: number;
  }>;
  recent_activities: Array<{
    id: string;
    action: string;
    resource_type: string;
    resource_id: string;
    actor: string;
    details: Record<string, unknown>;
    created_at: string;
  }>;
  ai_enabled: boolean;
}

export interface DataSource {
  id: string;
  name: string;
  source_type: "ORACLE_FUSION_HCM" | "GENERIC_REST" | "MOCK_HRIS";
  base_url: string;
  auth_type: string;
  credential_env_prefix: string;
  config_json: Record<string, unknown>;
  connection_status: "CONNECTED" | "DISCONNECTED" | "ERROR" | "UNCONFIGURED";
  connection_mode?: "mock" | "live";
  last_synced_at: string | null;
  last_execution?: {
    id: string;
    status: string;
    completed_at: string | null;
    duration_ms: number;
    records_extracted: number;
    records_created: number;
    records_updated: number;
    records_unchanged: number;
    records_failed: number;
  } | null;
  is_active: boolean;
  employee_count: number;
  created_at: string;
}

export interface EmployeeRecord {
  id: string;
  data_source: string;
  data_source_name: string;
  data_source_type: string;
  external_record_id: string;
  employee_number: string;
  first_name: string;
  last_name: string;
  full_name: string;
  email: string;
  employment_status: string;
  department: string;
  hire_date: string | null;
  effective_date: string | null;
  salary_amount: string | null;
  salary_currency: string;
  open_validation_issues: number;
  synced_at: string | null;
}

export interface EmployeeDetail extends EmployeeRecord {
  assignments: Array<{
    id: string;
    external_assignment_id: string;
    assignment_number: string;
    assignment_status: string;
    job_title: string;
    department: string;
    legal_employer?: string;
    location: string;
    is_primary: boolean;
  }>;
  validation_results: Array<{
    id: string;
    rule_code: string;
    rule_name: string;
    severity: string;
    error_description: string;
    field_name: string;
    actual_value: string;
    status: string;
    detected_at: string;
  }>;
}

export interface ValidationResultItem {
  id: string;
  data_source_name: string;
  rule_code: string;
  rule_name: string;
  employee_identifier: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  error_description: string;
  field_name: string;
  actual_value: string;
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
  detected_at: string;
}

export interface ReconciliationResultItem {
  id: string;
  job_name: string;
  employee_identifier: string;
  mismatch_type: string;
  field_name: string;
  source_a_value: string;
  source_b_value: string;
  severity: string;
  resolution_status: string;
  created_at: string;
}

export interface IntegrationExecutionItem {
  id: string;
  data_source_name: string;
  data_source_type: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number;
  records_extracted: number;
  records_created: number;
  records_updated: number;
  records_unchanged: number;
  records_processed: number;
  records_failed: number;
  retry_count: number;
  error_message: string;
  created_at: string;
}

export interface AIInvestigationItem {
  id: string;
  title: string;
  target_type: string;
  target_id: string;
  issue_type: string;
  severity: string;
  confidence: "LOW" | "MEDIUM" | "HIGH";
  status: string;
  model_used: string;
  prompt_summary: string;
  investigation_summary: string;
  confirmed_facts_json: string[];
  possible_causes_json: string[];
  evidence_references_json: string[];
  recommended_actions_json: string[];
  technical_report_markdown: string;
  requested_by_username: string;
  created_at: string;
}

export interface MonitoringSummary {
  running_tasks: number;
  pending_jobs: number;
  completed_tasks: number;
  failed_tasks: number;
  total_retries: number;
  avg_duration_ms: number;
  last_successful_sync: {
    data_source: string;
    completed_at: string;
  } | null;
  critical_alerts: number;
  redis_status: {
    available: boolean;
    eager_mode: boolean;
    error: string;
  };
}

export interface BackgroundTaskItem {
  id: string;
  celery_task_id: string;
  task_name: string;
  status: string;
  retry_count: number;
  max_retries: number;
  duration_ms: number;
  result_json: Record<string, unknown>;
  error_message: string;
  created_at: string;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  access: string;
  refresh: string;
}

export interface RegisterRequest {
  username: string;
  email: string;
  password: string;
  organization_name: string;
}

export interface RegisterResponse {
  user: User;
  access: string;
  refresh: string;
}

export interface TokenRefreshResponse {
  access: string;
  refresh?: string;
}

export interface EmployeeListParams {
  page?: number;
  search?: string;
  data_source?: string;
  employment_status?: string;
}

export interface CreateDataSourcePayload {
  name: string;
  source_type: DataSource["source_type"];
  base_url: string;
  auth_type: string;
  credential_env_prefix: string;
}

export interface ConnectionTestResponse {
  success: boolean;
  connection_status: string;
  message: string;
}

export interface AsyncSyncResponse {
  duplicate_prevented: boolean;
  task: {
    status: string;
    error_message?: string;
  };
}

export interface ValidationScanResponse {
  records_scanned: number;
  failures_found: number;
}

export interface UpdateValidationStatusPayload {
  status: "ACKNOWLEDGED" | "RESOLVED";
}

export interface RunReconciliationPayload {
  source_a: string;
  source_b: string;
}

export interface RunReconciliationResponse {
  total_compared: number;
  mismatch_count: number;
}

export interface ReconciliationJobItem {
  id: string;
  name: string;
  source_a: string;
  source_b: string;
  status: string;
  total_compared: number;
  matched_count: number;
  mismatch_count: number;
  started_at: string | null;
  completed_at: string | null;
}

export interface CreateInvestigationPayload {
  title: string;
  target_id: string;
  issue_type: string;
  prompt_summary: string;
  target_type: string;
}

export interface ExecutiveAnalyticsParams {
  data_source?: string;
  start_date?: string;
  end_date?: string;
}

export interface ExecutiveAnalyticsPayload {
  kpis: {
    overall_data_quality_score: number;
    integration_reliability_score: number;
    open_critical_issues: number;
    unresolved_discrepancies: number;
    sla_compliance_percentage: number;
  };
  data_quality: {
    total_employees: number;
    valid_employees: number;
    invalid_employees: number;
    duplicate_employees: number;
    missing_employees: number;
  };
  integration_analytics: {
    total_executions: number;
    successful_executions: number;
    failed_executions: number;
    partial_executions: number;
    avg_duration_ms: number;
    success_trend: Array<{ date: string; success_rate: number; total: number }>;
  };
  sla_monitoring: {
    total_policies: number;
    compliant_policies: number;
    sla_compliance_percentage: number;
    policies: Array<{
      policy_id: string;
      data_source: string;
      configured_thresholds: {
        max_duration_ms: number;
        max_sync_interval_hours: number;
        max_failure_rate_pct: number;
      };
      observed_performance: {
        avg_duration_ms: number;
        failure_rate_pct: number;
      };
      is_compliant: boolean;
      violations: string[];
    }>;
  };
  root_cause_analytics: {
    by_category: Array<{ category: string; count: number }>;
  };
  highest_risk_discrepancies: Array<{
    id: string;
    employee_identifier: string;
    affected_field: string;
    mismatch_type: string;
    sources: string;
    status: string;
    severity: string;
    occurrence_count: number;
    risk_score: number;
    score_explanation: string;
  }>;
  historical_quality_trend: Array<{
    date: string;
    overall_score: number;
  }>;
}

export type CsvReportType =
  | "employees"
  | "validations"
  | "reconciliations"
  | "executions";

export type PdfReportType =
  | "executive-quality"
  | "validation"
  | "reconciliation"
  | "integration-health"
  | "ai-investigation";

export type DemoStageStatus =
  | "NOT_STARTED"
  | "RUNNING"
  | "COMPLETED"
  | "FAILED"
  | "NEEDS_ATTENTION";

export interface DemoStageState {
  status: DemoStageStatus;
  last_executed_at: string | null;
  count?: number;
  active_task_count?: number;
  open_failures?: number;
  mismatch_count?: number;
  total_count?: number;
  last_report_type?: string | null;
}

export interface DemoSourceExecution {
  id: string;
  status: string;
  records_processed: number;
  records_created: number;
  records_updated: number;
  records_unchanged: number;
  duration_ms: number;
  error_message: string;
  completed_at: string | null;
}

export interface DemoSourceItem {
  id: string;
  name: string;
  source_type: string;
  connection_status: string;
  is_active: boolean;
  employee_count: number;
  last_synced_at: string | null;
  is_synthetic: boolean;
  latest_execution: DemoSourceExecution | null;
}

export interface DemoSampleTarget {
  label: string;
  target_type: string;
  target_id: string;
  issue_type: string;
  title: string;
}

export interface DemoWorkflowPayload {
  organization: {
    id: string;
    name: string;
    slug: string;
    industry: string;
    plan: string;
    is_synthetic_demo: boolean;
  };
  safety: {
    ai_enabled: boolean;
    live_oracle_allowed: boolean;
  };
  summary: {
    total_employees: number;
    connected_sources: number;
    overall_quality_score: number;
    four_dimensions: {
      completeness: number;
      validity: number;
      uniqueness: number;
      consistency: number;
    };
    open_failures: number;
    open_mismatches: number;
    total_investigations: number;
    pending_investigations: number;
  };
  stages: {
    data_sources: DemoStageState;
    synchronization: DemoStageState;
    validation: DemoStageState;
    reconciliation: DemoStageState;
    investigation: DemoStageState;
    reporting: DemoStageState;
  };
  sources: DemoSourceItem[];
  sync_tasks: Array<{
    id: string;
    task_name: string;
    status: string;
    retries: number;
    error_message: string;
    created_at: string;
    completed_at: string | null;
  }>;
  validation_breakdown: {
    total_evaluated: number;
    open_failures: number;
    by_severity: Array<{ severity: string; count: number }>;
    top_rules: Array<{
      rule_code: string;
      name: string;
      severity: string;
      open_count: number;
    }>;
  };
  latest_reconciliation: {
    id: string;
    name: string;
    status: string;
    source_a_id: string;
    source_a_name: string;
    source_b_id: string;
    source_b_name: string;
    total_employees_compared: number;
    matched_count: number;
    mismatch_count: number;
    missing_in_source_b: number;
    missing_in_source_a: number;
    duplicate_count: number;
    completed_at: string | null;
  } | null;
  recent_investigations: Array<{
    id: string;
    title: string;
    target_type: string;
    target_id: string;
    issue_type: string;
    severity: string;
    status: string;
    model_used: string;
    used_fallback: boolean;
    investigation_summary: string;
    evidence_references: string[];
    recommended_actions: string[];
    created_at: string;
  }>;
  sample_targets: DemoSampleTarget[];
}

export interface ReconciliationResultsParams {
  job?: string;
  mismatch_type?: string;
  severity?: string;
  resolution_status?: string;
  search?: string;
  page?: number;
}
