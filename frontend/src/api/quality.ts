import type {
  AIInvestigationItem,
  CreateInvestigationPayload,
  DashboardSummary,
  DemoWorkflowPayload,
  ExecutiveAnalyticsParams,
  ExecutiveAnalyticsPayload,
  PaginatedResponse,
  ReconciliationJobItem,
  ReconciliationResultItem,
  ReconciliationResultsParams,
  RunReconciliationPayload,
  RunReconciliationResponse,
  UpdateValidationStatusPayload,
  ValidationResultItem,
  ValidationScanResponse,
} from "../types/api";
import { apiClient } from "./client";

export async function getDemoWorkflow(
  signal?: AbortSignal
): Promise<DemoWorkflowPayload> {
  const res = signal
    ? await apiClient.get<DemoWorkflowPayload>("/demo/workflow/", { signal })
    : await apiClient.get<DemoWorkflowPayload>("/demo/workflow/");
  return res.data;
}

export async function getDashboardSummary(
  signal?: AbortSignal
): Promise<DashboardSummary> {
  const res = signal
    ? await apiClient.get<DashboardSummary>("/dashboard/summary/", { signal })
    : await apiClient.get<DashboardSummary>("/dashboard/summary/");
  return res.data;
}

export async function getExecutiveAnalytics(
  params: ExecutiveAnalyticsParams,
  signal?: AbortSignal
): Promise<ExecutiveAnalyticsPayload> {
  const res = await apiClient.get<ExecutiveAnalyticsPayload>("/analytics/executive/", {
    params,
    ...(signal ? { signal } : {}),
  });
  return res.data;
}

export async function listValidationResults(
  signal?: AbortSignal
): Promise<PaginatedResponse<ValidationResultItem>> {
  const res = signal
    ? await apiClient.get<PaginatedResponse<ValidationResultItem>>(
        "/validation-results/",
        { signal }
      )
    : await apiClient.get<PaginatedResponse<ValidationResultItem>>(
        "/validation-results/"
      );
  return res.data;
}

export async function runValidationScan(): Promise<ValidationScanResponse> {
  const res = await apiClient.post<ValidationScanResponse>(
    "/validation-rules/run-scan/",
    {}
  );
  return res.data;
}

export async function updateValidationResultStatus(
  id: string,
  payload: UpdateValidationStatusPayload
): Promise<ValidationResultItem> {
  const res = await apiClient.patch<ValidationResultItem>(
    `/validation-results/${id}/`,
    payload
  );
  return res.data;
}

export async function listReconciliationResults(
  paramsOrSignal?: ReconciliationResultsParams | AbortSignal,
  maybeSignal?: AbortSignal
): Promise<PaginatedResponse<ReconciliationResultItem>> {
  const isSignal =
    paramsOrSignal &&
    typeof paramsOrSignal === "object" &&
    "aborted" in paramsOrSignal;
  const params = isSignal ? undefined : (paramsOrSignal as ReconciliationResultsParams | undefined);
  const signal = isSignal ? (paramsOrSignal as AbortSignal) : maybeSignal;
  const config =
    params || signal
      ? {
          ...(params ? { params } : {}),
          ...(signal ? { signal } : {}),
        }
      : undefined;
  const res = config
    ? await apiClient.get<PaginatedResponse<ReconciliationResultItem>>(
        "/reconciliation-results/",
        config
      )
    : await apiClient.get<PaginatedResponse<ReconciliationResultItem>>(
        "/reconciliation-results/"
      );
  return res.data;
}

export async function listReconciliationJobs(
  signal?: AbortSignal
): Promise<PaginatedResponse<ReconciliationJobItem>> {
  const res = signal
    ? await apiClient.get<PaginatedResponse<ReconciliationJobItem>>(
        "/reconciliation-jobs/",
        { signal }
      )
    : await apiClient.get<PaginatedResponse<ReconciliationJobItem>>(
        "/reconciliation-jobs/"
      );
  return res.data;
}

export async function runReconciliationJob(
  payload: RunReconciliationPayload
): Promise<RunReconciliationResponse> {
  const res = await apiClient.post<RunReconciliationResponse>(
    "/reconciliation-jobs/run/",
    payload
  );
  return res.data;
}

export async function listInvestigations(
  signal?: AbortSignal
): Promise<PaginatedResponse<AIInvestigationItem>> {
  const res = signal
    ? await apiClient.get<PaginatedResponse<AIInvestigationItem>>("/investigations/", {
        signal,
      })
    : await apiClient.get<PaginatedResponse<AIInvestigationItem>>("/investigations/");
  return res.data;
}

export async function createInvestigation(
  payload: CreateInvestigationPayload
): Promise<AIInvestigationItem> {
  const res = await apiClient.post<AIInvestigationItem>("/investigations/", payload);
  return res.data;
}
