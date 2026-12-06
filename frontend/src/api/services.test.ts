import { describe, expect, it, vi } from "vitest";
import { apiClient } from "./client";
import { fetchCurrentUser, login, logout, refreshToken, register } from "./auth";
import { getEmployeeDetail, listEmployees } from "./employees";
import {
  createDataSource,
  getMonitoringSummary,
  listBackgroundTasks,
  listDataSources,
  listIntegrationExecutions,
  retryIntegrationExecution,
  syncDataSourceAsync,
  testDataSourceConnection,
} from "./integrations";
import {
  createInvestigation,
  getDashboardSummary,
  getExecutiveAnalytics,
  listInvestigations,
  listReconciliationJobs,
  listReconciliationResults,
  listValidationResults,
  runReconciliationJob,
  runValidationScan,
  updateValidationResultStatus,
} from "./quality";
import { exportCsvReport, exportPdfReport } from "./reports";

describe("Domain API service modules", () => {
  it("calls auth endpoints with expected methods and payloads", async () => {
    const postSpy = vi
      .spyOn(apiClient, "post")
      .mockResolvedValue({ data: { access: "a", refresh: "r" } });
    const getSpy = vi.spyOn(apiClient, "get").mockResolvedValue({ data: { id: "u1" } });

    await login({ username: "admin", password: "pw" });
    expect(postSpy).toHaveBeenCalledWith("/auth/login/", {
      username: "admin",
      password: "pw",
    });

    await register({
      username: "admin",
      email: "a@b.test",
      password: "pw",
      organization_name: "Acme",
    });
    expect(postSpy).toHaveBeenCalledWith("/auth/register/", {
      username: "admin",
      email: "a@b.test",
      password: "pw",
      organization_name: "Acme",
    });

    await fetchCurrentUser();
    expect(getSpy).toHaveBeenCalledWith("/auth/me/");

    await refreshToken("r");
    expect(postSpy).toHaveBeenCalledWith("/auth/refresh/", { refresh: "r" });

    await logout("r");
    expect(postSpy).toHaveBeenCalledWith("/auth/logout/", { refresh: "r" });
  });

  it("calls employee endpoints with query params and signal", async () => {
    const controller = new AbortController();
    const getSpy = vi.spyOn(apiClient, "get").mockResolvedValue({ data: { count: 0, results: [] } });

    await listEmployees({ page: 2, search: "maya" }, controller.signal);
    expect(getSpy).toHaveBeenCalledWith("/employees/", {
      params: { page: 2, search: "maya" },
      signal: controller.signal,
    });

    await getEmployeeDetail("emp-1", controller.signal);
    expect(getSpy).toHaveBeenCalledWith("/employees/emp-1/", {
      signal: controller.signal,
    });
  });

  it("calls integration endpoints and propagates errors", async () => {
    const getSpy = vi.spyOn(apiClient, "get").mockResolvedValue({ data: { results: [] } });
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { ok: true } });

    await listDataSources();
    expect(getSpy).toHaveBeenCalledWith("/data-sources/");

    await createDataSource({
      name: "Mock",
      source_type: "MOCK_HRIS",
      base_url: "",
      auth_type: "NONE",
      credential_env_prefix: "",
    });
    expect(postSpy).toHaveBeenCalledWith("/data-sources/", {
      name: "Mock",
      source_type: "MOCK_HRIS",
      base_url: "",
      auth_type: "NONE",
      credential_env_prefix: "",
    });

    await testDataSourceConnection("ds-1");
    expect(postSpy).toHaveBeenCalledWith("/data-sources/ds-1/test-connection/");

    await syncDataSourceAsync("ds-1");
    expect(postSpy).toHaveBeenCalledWith("/data-sources/ds-1/sync-async/");

    await listIntegrationExecutions();
    expect(getSpy).toHaveBeenCalledWith("/executions/");

    await retryIntegrationExecution("ex-1");
    expect(postSpy).toHaveBeenCalledWith("/executions/ex-1/retry/");

    await getMonitoringSummary();
    expect(getSpy).toHaveBeenCalledWith("/monitoring/summary/");

    await listBackgroundTasks();
    expect(getSpy).toHaveBeenCalledWith("/tasks/");

    postSpy.mockRejectedValueOnce(new Error("409 Conflict"));
    await expect(syncDataSourceAsync("ds-1")).rejects.toThrow("409 Conflict");
  });

  it("calls quality and reports endpoints cleanly", async () => {
    const getSpy = vi.spyOn(apiClient, "get").mockResolvedValue({ data: "csv-bytes" });
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { ok: true } });
    const patchSpy = vi.spyOn(apiClient, "patch").mockResolvedValue({ data: { id: "v1" } });

    await getDashboardSummary();
    expect(getSpy).toHaveBeenCalledWith("/dashboard/summary/");

    await getExecutiveAnalytics({ data_source: "ds-1" });
    expect(getSpy).toHaveBeenCalledWith("/analytics/executive/", {
      params: { data_source: "ds-1" },
    });

    await listValidationResults();
    expect(getSpy).toHaveBeenCalledWith("/validation-results/");

    await runValidationScan();
    expect(postSpy).toHaveBeenCalledWith("/validation-rules/run-scan/", {});

    await updateValidationResultStatus("v1", { status: "RESOLVED" });
    expect(patchSpy).toHaveBeenCalledWith("/validation-results/v1/", {
      status: "RESOLVED",
    });

    await listReconciliationResults();
    expect(getSpy).toHaveBeenCalledWith("/reconciliation-results/");

    await listReconciliationJobs();
    expect(getSpy).toHaveBeenCalledWith("/reconciliation-jobs/");

    await runReconciliationJob({ source_a: "a", source_b: "b" });
    expect(postSpy).toHaveBeenCalledWith("/reconciliation-jobs/run/", {
      source_a: "a",
      source_b: "b",
    });

    await listInvestigations();
    expect(getSpy).toHaveBeenCalledWith("/investigations/");

    await createInvestigation({
      title: "Check",
      target_id: "EMP-1",
      issue_type: "GENERAL",
      prompt_summary: "Summary",
      target_type: "RECONCILIATION_RESULT",
    });
    expect(postSpy).toHaveBeenCalledWith("/investigations/", {
      title: "Check",
      target_id: "EMP-1",
      issue_type: "GENERAL",
      prompt_summary: "Summary",
      target_type: "RECONCILIATION_RESULT",
    });

    const csvBlob = await exportCsvReport("employees");
    expect(csvBlob).toBeInstanceOf(Blob);
    expect(getSpy).toHaveBeenCalledWith("/reports/export/employees/", {
      responseType: "blob",
    });

    const pdfBlob = await exportPdfReport("validation");
    expect(pdfBlob).toBeInstanceOf(Blob);
    expect(getSpy).toHaveBeenCalledWith("/reports/pdf/validation/", {
      responseType: "blob",
    });
  });
});
