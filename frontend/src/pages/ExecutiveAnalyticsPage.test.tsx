import type { ReactNode } from "react";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { mockDataSource, renderWithProviders } from "../test/testUtils";
import { ExecutiveAnalyticsPage } from "./ExecutiveAnalyticsPage";

vi.mock("recharts", async () => {
  const actual = await vi.importActual<typeof import("recharts")>("recharts");
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => (
      <div style={{ width: 600, height: 240 }}>{children}</div>
    ),
  };
});

const mockAnalyticsPayload = {
  kpis: {
    overall_data_quality_score: 91.2,
    integration_reliability_score: 96.5,
    open_critical_issues: 3,
    unresolved_discrepancies: 7,
    sla_compliance_percentage: 100,
  },
  data_quality: {
    total_employees: 500,
    valid_employees: 456,
    invalid_employees: 44,
    duplicate_employees: 2,
    missing_employees: 1,
  },
  integration_analytics: {
    total_executions: 20,
    successful_executions: 19,
    failed_executions: 1,
    partial_executions: 0,
    avg_duration_ms: 420,
    success_trend: [{ date: "2026-12-05", success_rate: 95, total: 10 }],
  },
  sla_monitoring: {
    total_policies: 1,
    compliant_policies: 1,
    sla_compliance_percentage: 100,
    policies: [],
  },
  root_cause_analytics: {
    by_category: [{ category: "FORMAT", count: 12 }],
  },
  highest_risk_discrepancies: [
    {
      id: "drift-1",
      employee_identifier: "EMP-1002",
      affected_field: "salary_amount",
      mismatch_type: "SALARY_MISMATCH",
      sources: "Workday vs Oracle",
      status: "OPEN",
      severity: "CRITICAL",
      occurrence_count: 3,
      risk_score: 88,
      score_explanation: "Critical severity + recurring drift",
    },
  ],
  historical_quality_trend: [{ date: "2026-12-05", overall_score: 91.2 }],
};

describe("ExecutiveAnalyticsPage", () => {
  it("shows loading state while analytics data is pending", () => {
    vi.spyOn(apiClient, "get").mockImplementation(() => new Promise(() => {}));
    const { container } = renderWithProviders(<ExecutiveAnalyticsPage />);
    expect(container.querySelectorAll(".animate-pulse")).toHaveLength(6);
  });

  it("renders KPIs, chart sections, and highest-risk discrepancies", async () => {
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/data-sources/") return { data: { count: 1, results: [mockDataSource] } };
      return { data: mockAnalyticsPayload };
    });

    renderWithProviders(<ExecutiveAnalyticsPage />);

    expect(await screen.findByText("91.2%")).toBeInTheDocument();
    expect(screen.getByText("96.5%")).toBeInTheDocument();
    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(screen.getByText("Historical Data Quality Trend")).toBeInTheDocument();
    expect(screen.getByText("Integration Success Trend (%)")).toBeInTheDocument();
    expect(screen.getByText("Top Recurring Failure Categories")).toBeInTheDocument();
    expect(screen.getByText("EMP-1002")).toBeInTheDocument();
    expect(screen.getByText("88 / 100")).toBeInTheDocument();
  });

  it("renders empty discrepancy message when highest_risk_discrepancies is empty", async () => {
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/data-sources/") return { data: { count: 0, results: [] } };
      return {
        data: { ...mockAnalyticsPayload, highest_risk_discrepancies: [] },
      };
    });

    renderWithProviders(<ExecutiveAnalyticsPage />);

    expect(
      await screen.findByText("No open or recurring drift discrepancies detected.")
    ).toBeInTheDocument();
  });

  it("re-queries analytics when data source and date filters change", async () => {
    const getSpy = vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/data-sources/") return { data: { count: 1, results: [mockDataSource] } };
      return { data: mockAnalyticsPayload };
    });

    const { container } = renderWithProviders(<ExecutiveAnalyticsPage />);
    expect(await screen.findByText("91.2%")).toBeInTheDocument();

    fireEvent.change(screen.getByDisplayValue("All Data Sources"), {
      target: { value: "ds-1" },
    });
    const dateInputs = container.querySelectorAll('input[type="date"]');
    fireEvent.change(dateInputs[0], { target: { value: "2026-12-01" } });
    fireEvent.change(dateInputs[1], { target: { value: "2026-12-06" } });

    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith(
        "/analytics/executive/",
        expect.objectContaining({
          params: {
            data_source: "ds-1",
            start_date: "2026-12-01",
            end_date: "2026-12-06",
          },
        })
      );
    });
  });

  it("displays error state when analytics request fails and restores data on retry", async () => {
    let failAnalytics = true;
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/data-sources/") return { data: { count: 0, results: [] } };
      if (failAnalytics) throw new Error("Server error");
      return { data: mockAnalyticsPayload };
    });

    const { container } = renderWithProviders(<ExecutiveAnalyticsPage />);

    expect(
      await screen.findByText("Failed to load executive analytics.")
    ).toBeInTheDocument();
    expect(container.querySelectorAll(".animate-pulse")).toHaveLength(0);

    failAnalytics = false;
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText("91.2%")).toBeInTheDocument();
    expect(
      screen.queryByText("Failed to load executive analytics.")
    ).not.toBeInTheDocument();
  });
});
