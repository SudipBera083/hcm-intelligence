import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { renderWithProviders } from "../test/testUtils";
import { MonitoringPage } from "./MonitoringPage";

const mockMonitoringSummary = {
  running_tasks: 1,
  pending_jobs: 2,
  completed_tasks: 18,
  failed_tasks: 1,
  total_retries: 3,
  avg_duration_ms: 250,
  critical_alerts: 1,
  last_successful_sync: {
    data_source: "Workday Production",
    completed_at: "2026-12-06T08:00:00Z",
  },
  redis_status: {
    available: false,
    eager_mode: true,
  },
};

const mockExecution = {
  id: "exec-12345678",
  data_source_name: "Workday Production",
  status: "FAILED",
  duration_ms: 410,
  records_extracted: 10,
  records_created: 0,
  records_updated: 0,
  records_unchanged: 0,
  records_failed: 10,
  error_message: "Timeout connecting to endpoint",
};

const mockBackgroundTask = {
  id: "task-1",
  task_name: "sync_data_source",
  status: "FAILED",
  retry_count: 1,
  max_retries: 3,
  duration_ms: 410,
  error_message: "Transient timeout",
};

describe("MonitoringPage", () => {
  it("renders monitoring summary, executions, background tasks, and supports retry", async () => {
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/monitoring/summary/") return { data: mockMonitoringSummary };
      if (url === "/tasks/") return { data: { count: 1, results: [mockBackgroundTask] } };
      return { data: { count: 1, results: [mockExecution] } };
    });
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValueOnce({ data: {} });

    renderWithProviders(<MonitoringPage />);

    expect(await screen.findByText(/Local Eager Mode \(Redis optional\)/)).toBeInTheDocument();
    expect(screen.getByText("250 ms")).toBeInTheDocument();
    expect(screen.getByText("Timeout connecting to endpoint")).toBeInTheDocument();
    expect(screen.getByText("Background Task Queue History (1)")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Execution retried.")).toBeInTheDocument();
    expect(postSpy).toHaveBeenCalledWith("/executions/exec-12345678/retry/");
  });

  it("renders empty executions state and error toast when monitoring fetch fails", async () => {
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/monitoring/summary/") return { data: mockMonitoringSummary };
      return { data: { count: 0, results: [] } };
    });

    const { unmount } = renderWithProviders(<MonitoringPage />);
    expect(await screen.findByText("No integration executions yet")).toBeInTheDocument();
    unmount();

    vi.spyOn(apiClient, "get").mockRejectedValue(new Error("500"));
    renderWithProviders(<MonitoringPage />);
    expect(await screen.findByText("Failed to load monitoring data.")).toBeInTheDocument();
  });
});
