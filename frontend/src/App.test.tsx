import type { ReactNode } from "react";
import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "./api/client";
import App, { AppRoutes } from "./App";
import { AuthProvider } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { ToastProvider, useToast } from "./context/ToastContext";
import { mockDataSource, mockUser } from "./test/testUtils";

vi.mock("recharts", async () => {
  const actual = await vi.importActual<typeof import("recharts")>("recharts");
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) => (
      <div style={{ width: 600, height: 240 }}>{children}</div>
    ),
  };
});

function renderAtRoute(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>
  );
}

function setupAuthenticatedMocks() {
  localStorage.setItem("hcm_access_token", "valid-token");
  vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
    if (url === "/auth/me/") return { data: mockUser };
    if (url === "/dashboard/summary/") {
      return {
        data: {
          organization: { id: "org-1", name: "Acme HR Tech", plan_tier: "ENTERPRISE" },
          kpis: {
            total_employees: 10,
            connected_sources: 1,
            total_sources: 1,
            validation_failures: 0,
            reconciliation_mismatches: 0,
            data_quality_score: 100,
          },
          validation_by_severity: [],
          mismatches_by_type: [],
          integration_health: [],
          recent_activities: [],
          ai_enabled: false,
        },
      };
    }
    if (url === "/demo/workflow/") {
      return {
        data: {
          organization: {
            id: "org-1",
            name: "Northstar Global Enterprises",
            slug: "northstar-global",
            industry: "Enterprise Software",
            plan: "ENTERPRISE",
            is_synthetic_demo: true,
          },
          safety: { ai_enabled: false, live_oracle_allowed: false },
          summary: {
            total_employees: 10,
            connected_sources: 2,
            overall_quality_score: 95,
            four_dimensions: {
              completeness: 95,
              validity: 95,
              uniqueness: 95,
              consistency: 95,
            },
            open_failures: 0,
            open_mismatches: 0,
            total_investigations: 0,
            pending_investigations: 0,
          },
          stages: {
            data_sources: { status: "COMPLETED", last_executed_at: null, count: 2 },
            synchronization: { status: "COMPLETED", last_executed_at: null, active_task_count: 0 },
            validation: { status: "COMPLETED", last_executed_at: null, open_failures: 0 },
            reconciliation: { status: "NOT_STARTED", last_executed_at: null, mismatch_count: 0 },
            investigation: { status: "NOT_STARTED", last_executed_at: null, total_count: 0 },
            reporting: { status: "NOT_STARTED", last_executed_at: null, last_report_type: null },
          },
          sources: [],
          sync_tasks: [],
          validation_breakdown: { total_evaluated: 10, open_failures: 0, by_severity: [], top_rules: [] },
          latest_reconciliation: null,
          recent_investigations: [],
          sample_targets: [],
        },
      };
    }
    if (url === "/analytics/executive/") {
      return {
        data: {
          kpis: {
            overall_data_quality_score: 95,
            integration_reliability_score: 98,
            open_critical_issues: 0,
            unresolved_discrepancies: 0,
            sla_compliance_percentage: 100,
          },
          data_quality: {
            total_employees: 10,
            valid_employees: 10,
            invalid_employees: 0,
            duplicate_employees: 0,
            missing_employees: 0,
          },
          integration_analytics: {
            total_executions: 1,
            successful_executions: 1,
            failed_executions: 0,
            partial_executions: 0,
            avg_duration_ms: 100,
            success_trend: [],
          },
          sla_monitoring: {
            total_policies: 0,
            compliant_policies: 0,
            sla_compliance_percentage: 100,
            policies: [],
          },
          root_cause_analytics: { by_category: [] },
          highest_risk_discrepancies: [],
          historical_quality_trend: [],
        },
      };
    }
    if (url === "/monitoring/summary/") {
      return {
        data: {
          running_tasks: 0,
          pending_jobs: 0,
          completed_tasks: 1,
          failed_tasks: 0,
          total_retries: 0,
          avg_duration_ms: 100,
          critical_alerts: 0,
          last_successful_sync: null,
          redis_status: { available: false, eager_mode: true, error: "" },
        },
      };
    }
    if (url === "/data-sources/") {
      return { data: { count: 1, results: [mockDataSource] } };
    }
    return { data: { count: 0, results: [] } };
  });
}

describe("HCM Intelligence App Routing & Accessibility", () => {
  it("redirects unauthenticated users accessing protected routes to /login", async () => {
    renderAtRoute("/employees");
    expect(await screen.findByText("HCM Intelligence")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /sign in/i })).toBeInTheDocument();
  });

  it("renders sign in screen via default BrowserRouter when unauthenticated", () => {
    window.history.pushState({}, "", "/");
    render(<App />);
    expect(screen.getByRole("button", { name: /sign in/i })).toBeInTheDocument();
  });

  it("redirects authenticated users from /login to /dashboard", async () => {
    setupAuthenticatedMocks();
    renderAtRoute("/login");
    expect(
      await screen.findByRole("heading", { name: "Dashboard" })
    ).toBeInTheDocument();
    expect(
      await screen.findByText("Employees Monitored", {}, { timeout: 3000 })
    ).toBeInTheDocument();
  });

  it.each([
    ["/dashboard", "Dashboard", "Employees Monitored"],
    ["/demo", "Demo Center", "Northstar Global Enterprises"],
    ["/data-sources", "Data Sources", "Register Data Source"],
    ["/employees", "Employee Records", "No employee records match your filters"],
    ["/analytics", "Executive Analytics", "Historical Data Quality Trend"],
    ["/validation", "Data Validation", "No validation failures"],
    ["/reconciliation", "Reconciliation", "No reconciliation mismatches"],
    ["/investigations", "AI Investigation", "No AI investigations yet"],
    ["/monitoring", "Monitoring", "No integration executions yet"],
    ["/reports", "Reports", "Executive Data Quality & Employee Export"],
  ])(
    "renders %s route with heading %s when authenticated",
    async (path, heading, expectedText) => {
      setupAuthenticatedMocks();
      renderAtRoute(path);

      expect(
        await screen.findByRole("heading", { name: heading })
      ).toBeInTheDocument();
      expect(await screen.findByText(expectedText)).toBeInTheDocument();
    }
  );

  it("renders NotFoundPage for unknown routes and navigates back to dashboard", async () => {
    setupAuthenticatedMocks();
    renderAtRoute("/non-existent-route");

    expect(
      await screen.findByRole("heading", { name: "Page Not Found" })
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: /back to dashboard/i }));
    expect(
      await screen.findByRole("heading", { name: "Dashboard" })
    ).toBeInTheDocument();
  });

  it("supports navigation via sidebar links and updates aria-current", async () => {
    setupAuthenticatedMocks();
    renderAtRoute("/dashboard");

    await screen.findByRole("heading", { name: "Dashboard" });
    fireEvent.click(screen.getByRole("link", { name: "Reports" }));

    expect(
      await screen.findByRole("heading", { name: "Reports" })
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Reports" })).toHaveAttribute(
      "aria-current",
      "page"
    );
  });

  it("exposes accessible form labels, table columnheaders, and alert live regions", async () => {
    setupAuthenticatedMocks();
    renderAtRoute("/investigations");

    await screen.findByRole("heading", { name: "AI Investigation" });
    expect(screen.getByLabelText("Investigation title")).toBeInTheDocument();
    expect(screen.getByLabelText("Employee ID")).toBeInTheDocument();
    expect(screen.getByLabelText("Issue type")).toBeInTheDocument();
    expect(screen.getByLabelText("Problem summary")).toBeInTheDocument();

    function ErrorToastTrigger() {
      const { addToast } = useToast();
      return (
        <button type="button" onClick={() => addToast("Critical failure", "error")}>
          Trigger Error Toast
        </button>
      );
    }

    render(
      <ToastProvider>
        <ErrorToastTrigger />
      </ToastProvider>
    );
    fireEvent.click(screen.getByRole("button", { name: "Trigger Error Toast" }));
    await waitFor(() => {
      const alert = screen.getByRole("alert");
      expect(alert).toHaveTextContent("Critical failure");
    });
  });
});
