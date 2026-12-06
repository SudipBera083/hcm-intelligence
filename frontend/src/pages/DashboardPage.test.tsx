import type { ReactNode } from "react";
import { fireEvent, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { renderWithProviders } from "../test/testUtils";
import type { DashboardSummary } from "../types/api";
import { DashboardPage } from "./DashboardPage";

vi.mock("recharts", async () => {
  const actual = await vi.importActual<typeof import("recharts")>("recharts");
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => (
      <div style={{ width: 600, height: 300 }}>{children}</div>
    ),
  };
});

const mockDashboardSummary: DashboardSummary = {
  organization: {
    id: "org-1",
    name: "Northstar Global Enterprises",
    slug: "northstar-global-enterprises",
    industry: "SYNTHETIC_ENTERPRISE_DEMO",
    plan_tier: "ENTERPRISE",
    is_synthetic_demo: true,
  },
  kpis: {
    total_employees: 39800,
    connected_sources: 2,
    total_sources: 2,
    validation_failures: 3160,
    critical_issues: 1227,
    reconciliation_mismatches: 4117,
    pending_investigations: 3,
    data_quality_score: 93.4,
    last_successful_sync_at: "2026-12-06T08:00:00Z",
  },
  quality_breakdown: {
    overall_score: 93.4,
    completeness: 99.9,
    validity: 97.0,
    uniqueness: 97.0,
    consistency: 79.8,
    methodology: "Weighted 4-pillar deterministic scoring",
  },
  validation_by_severity: [
    { severity: "CRITICAL", count: 1227 },
    { severity: "HIGH", count: 910 },
  ],
  mismatches_by_type: [
    { type: "SALARY_MISMATCH", count: 1312 },
    { type: "FIELD_MISMATCH", count: 1058 },
  ],
  latest_reconciliation: {
    id: "rec-job-1",
    name: "Northstar Oracle vs HRIS Reconciliation",
    status: "COMPLETED",
    source_a_name: "Northstar Oracle Fusion HCM (Synthetic)",
    source_b_name: "Northstar Global HRIS (Synthetic)",
    total_compared: 20400,
    matched_count: 16283,
    mismatch_count: 3117,
    missing_in_a_count: 313,
    missing_in_b_count: 287,
    duplicate_count: 400,
    completed_at: "2026-12-06T08:05:00Z",
  },
  integration_health: [
    {
      id: "ds-1",
      name: "Northstar Oracle Fusion HCM (Synthetic)",
      source_type: "ORACLE_FUSION_HCM",
      connection_status: "CONNECTED",
      last_synced_at: "2026-12-06T08:00:00Z",
      latest_execution_status: "SUCCESS",
      latest_records_processed: 19687,
      latest_error_message: "",
    },
    {
      id: "ds-2",
      name: "Northstar Global HRIS (Synthetic)",
      source_type: "MOCK_HRIS",
      connection_status: "CONNECTED",
      last_synced_at: "2026-12-06T08:01:00Z",
      latest_execution_status: "SUCCESS",
      latest_records_processed: 20113,
      latest_error_message: "",
    },
  ],
  recent_investigations: [
    {
      id: "inv-1",
      title: "Salary Discrepancy for NSG-000010",
      target_id: "NSG-000010",
      issue_type: "SALARY_MISMATCH",
      severity: "HIGH",
      confidence: "HIGH",
      status: "AI_DISABLED",
      model_used: "deterministic-evidence-analyzer",
      investigation_summary: "Detected salary mismatch across Oracle and HRIS.",
      recommended_actions: ["Verify effective compensation payload."],
      created_at: "2026-12-06T08:06:00Z",
    },
  ],
  quality_history: [],
  recent_activities: [
    {
      id: "act-1",
      action: "ENTERPRISE_DEMO_GENERATED",
      resource_type: "Organization",
      resource_id: "org-1",
      actor: "demo_northstar",
      details: {},
      created_at: "2026-12-06T08:00:00Z",
    },
  ],
  ai_enabled: false,
};

function renderDashboard() {
  return renderWithProviders(
    <MemoryRouter>
      <DashboardPage />
    </MemoryRouter>
  );
}

describe("DashboardPage", () => {
  it("shows loading state while fetching dashboard summary", () => {
    vi.spyOn(apiClient, "get").mockImplementationOnce(() => new Promise(() => {}));
    const { container } = renderDashboard();
    expect(container.querySelectorAll(".animate-pulse")).toHaveLength(6);
  });

  it("renders Northstar demo badge, KPIs, reconciliation counts, investigations, and drill-down links", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({ data: mockDashboardSummary });

    renderDashboard();

    expect(await screen.findByText("Northstar Global Enterprises")).toBeInTheDocument();
    expect(screen.getByText("SYNTHETIC ENTERPRISE DEMO")).toBeInTheDocument();
    expect(screen.getAllByText("39,800").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("4,117")).toBeInTheDocument();
    expect(screen.getByText("1,227")).toBeInTheDocument();
    expect(screen.getAllByText("2 / 2").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("93.4% Overall")).toBeInTheDocument();

    // Mutually exclusive EmployeeMatch-level counts
    expect(screen.getByText("20,400")).toBeInTheDocument();
    expect(screen.getByText("16,283")).toBeInTheDocument();
    expect(screen.getByText("3,117")).toBeInTheDocument();
    expect(screen.getByText("313")).toBeInTheDocument();
    expect(screen.getByText("287")).toBeInTheDocument();
    expect(screen.getByText("400")).toBeInTheDocument();

    // Synthetic Oracle indicator and deterministic AI fallback indicator
    expect(screen.getByText("Synthetic / Mock Mode")).toBeInTheDocument();
    expect(screen.getByText("Deterministic Fallback (No Live LLM)")).toBeInTheDocument();
    expect(screen.getByText("Salary Discrepancy for NSG-000010")).toBeInTheDocument();
    expect(screen.getByText(/Insufficient historical snapshots/)).toBeInTheDocument();

    // Drill-down navigation links
    expect(screen.getByRole("link", { name: /Employees Monitored/i })).toHaveAttribute(
      "href",
      "/employees"
    );
    expect(screen.getByRole("link", { name: /Critical Issues/i })).toHaveAttribute(
      "href",
      "/validation"
    );
    expect(screen.getByRole("link", { name: /Total Discrepancies/i })).toHaveAttribute(
      "href",
      "/reconciliation"
    );
    expect(screen.getByRole("link", { name: /Pending Investigations/i })).toHaveAttribute(
      "href",
      "/investigations"
    );
  });

  it("renders empty states when reconciliation, investigations, mismatches, and activities are empty", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({
      data: {
        ...mockDashboardSummary,
        mismatches_by_type: [],
        latest_reconciliation: null,
        recent_investigations: [],
        recent_activities: [],
      },
    });

    renderDashboard();

    expect(await screen.findByText(/No completed reconciliation job recorded yet/)).toBeInTheDocument();
    expect(screen.getByText("No AI investigations have been generated yet.")).toBeInTheDocument();
    expect(screen.getByText("No unresolved discrepancy categories recorded.")).toBeInTheDocument();
    expect(screen.getByText("No recent activity logged.")).toBeInTheDocument();
  });

  it("renders error banner and retries on click when dashboard summary fails", async () => {
    const getSpy = vi
      .spyOn(apiClient, "get")
      .mockRejectedValueOnce(new Error("500"))
      .mockResolvedValueOnce({ data: mockDashboardSummary });

    renderDashboard();

    expect(await screen.findByText("Failed to load dashboard metrics.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Northstar Global Enterprises")).toBeInTheDocument();
    expect(getSpy).toHaveBeenCalledTimes(2);
  });
});
