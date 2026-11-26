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
    plan_tier: string;
  };
  kpis: {
    total_employees: number;
    connected_sources: number;
    total_sources: number;
    validation_failures: number;
    reconciliation_mismatches: number;
    data_quality_score: number;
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
  integration_health: Array<{
    id: string;
    name: string;
    source_type: string;
    connection_status: string;
    last_synced_at: string | null;
    latest_execution_status: string | null;
    latest_records_processed: number;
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
