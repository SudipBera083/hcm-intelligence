import type {
  AsyncSyncResponse,
  BackgroundTaskItem,
  ConnectionTestResponse,
  CreateDataSourcePayload,
  DataSource,
  IntegrationExecutionItem,
  MonitoringSummary,
  PaginatedResponse,
} from "../types/api";
import { apiClient } from "./client";

export async function listDataSources(
  signal?: AbortSignal
): Promise<PaginatedResponse<DataSource>> {
  const res = signal
    ? await apiClient.get<PaginatedResponse<DataSource>>("/data-sources/", { signal })
    : await apiClient.get<PaginatedResponse<DataSource>>("/data-sources/");
  return res.data;
}

export async function createDataSource(
  payload: CreateDataSourcePayload
): Promise<DataSource> {
  const res = await apiClient.post<DataSource>("/data-sources/", payload);
  return res.data;
}

export async function testDataSourceConnection(
  id: string
): Promise<ConnectionTestResponse> {
  const res = await apiClient.post<ConnectionTestResponse>(
    `/data-sources/${id}/test-connection/`
  );
  return res.data;
}

export async function syncDataSourceAsync(id: string): Promise<AsyncSyncResponse> {
  const res = await apiClient.post<AsyncSyncResponse>(
    `/data-sources/${id}/sync-async/`
  );
  return res.data;
}

export async function listIntegrationExecutions(
  signal?: AbortSignal
): Promise<PaginatedResponse<IntegrationExecutionItem>> {
  const res = signal
    ? await apiClient.get<PaginatedResponse<IntegrationExecutionItem>>("/executions/", {
        signal,
      })
    : await apiClient.get<PaginatedResponse<IntegrationExecutionItem>>("/executions/");
  return res.data;
}

export async function retryIntegrationExecution(id: string): Promise<void> {
  await apiClient.post(`/executions/${id}/retry/`);
}

export async function getMonitoringSummary(
  signal?: AbortSignal
): Promise<MonitoringSummary> {
  const res = signal
    ? await apiClient.get<MonitoringSummary>("/monitoring/summary/", { signal })
    : await apiClient.get<MonitoringSummary>("/monitoring/summary/");
  return res.data;
}

export async function listBackgroundTasks(
  signal?: AbortSignal
): Promise<PaginatedResponse<BackgroundTaskItem>> {
  const res = signal
    ? await apiClient.get<PaginatedResponse<BackgroundTaskItem>>("/tasks/", { signal })
    : await apiClient.get<PaginatedResponse<BackgroundTaskItem>>("/tasks/");
  return res.data;
}
