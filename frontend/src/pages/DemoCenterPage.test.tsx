import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { ToastProvider } from "../context/ToastContext";
import { DemoCenterPage } from "./DemoCenterPage";
import type { DemoWorkflowPayload } from "../types/api";

const mockWorkflow: DemoWorkflowPayload = {
  organization: {
    id: "org-1",
    name: "Northstar Global Enterprises",
    slug: "northstar-global",
    industry: "Enterprise Software",
    plan: "ENTERPRISE",
    is_synthetic_demo: true,
  },
  safety: {
    ai_enabled: false,
    live_oracle_allowed: false,
  },
  summary: {
    total_employees: 39800,
    connected_sources: 2,
    overall_quality_score: 93.4,
    four_dimensions: {
      completeness: 96.2,
      validity: 94.1,
      uniqueness: 98.5,
      consistency: 87.3,
    },
    open_failures: 3560,
    open_mismatches: 4609,
    total_investigations: 3,
    pending_investigations: 0,
  },
  stages: {
    data_sources: { status: "COMPLETED", last_executed_at: null, count: 2 },
    synchronization: {
      status: "COMPLETED",
      last_executed_at: "2026-12-06T10:00:00Z",
      active_task_count: 0,
    },
    validation: {
      status: "NEEDS_ATTENTION",
      last_executed_at: "2026-12-06T10:05:00Z",
      open_failures: 3560,
    },
    reconciliation: {
      status: "NEEDS_ATTENTION",
      last_executed_at: "2026-12-06T10:10:00Z",
      mismatch_count: 3117,
    },
    investigation: {
      status: "COMPLETED",
      last_executed_at: "2026-12-06T10:15:00Z",
      total_count: 3,
    },
    reporting: {
      status: "NOT_STARTED",
      last_executed_at: null,
      last_report_type: null,
    },
  },
  sources: [
    {
      id: "src-a",
      name: "Northstar Oracle Fusion HCM",
      source_type: "ORACLE_FUSION_HCM",
      connection_status: "CONNECTED",
      is_active: true,
      employee_count: 19900,
      last_synced_at: "2026-12-06T10:00:00Z",
      is_synthetic: true,
      latest_execution: {
        id: "exec-a",
        status: "SUCCESS",
        records_processed: 19900,
        records_created: 0,
        records_updated: 0,
        records_unchanged: 19900,
        duration_ms: 42,
        error_message: "",
        completed_at: "2026-12-06T10:00:00Z",
      },
    },
    {
      id: "src-b",
      name: "Northstar Enterprise HRIS",
      source_type: "MOCK_HRIS",
      connection_status: "CONNECTED",
      is_active: true,
      employee_count: 19900,
      last_synced_at: "2026-12-06T10:00:00Z",
      is_synthetic: true,
      latest_execution: {
        id: "exec-b",
        status: "FAILED",
        records_processed: 0,
        records_created: 0,
        records_updated: 0,
        records_unchanged: 0,
        duration_ms: 12,
        error_message: "Simulated transient timeout",
        completed_at: "2026-12-06T10:00:00Z",
      },
    },
  ],
  sync_tasks: [],
  validation_breakdown: {
    total_evaluated: 39800,
    open_failures: 3560,
    by_severity: [{ severity: "HIGH", count: 1200 }],
    top_rules: [
      {
        rule_code: "VAL-001",
        name: "Missing Work Email",
        severity: "HIGH",
        open_count: 850,
      },
    ],
  },
  latest_reconciliation: {
    id: "job-1",
    name: "Northstar Oracle vs HRIS Reconciliation",
    status: "COMPLETED",
    source_a_id: "src-a",
    source_a_name: "Northstar Oracle Fusion HCM",
    source_b_id: "src-b",
    source_b_name: "Northstar Enterprise HRIS",
    total_employees_compared: 20400,
    matched_count: 16283,
    mismatch_count: 3117,
    missing_in_source_b: 313,
    missing_in_source_a: 287,
    duplicate_count: 400,
    completed_at: "2026-12-06T10:10:00Z",
  },
  recent_investigations: [
    {
      id: "inv-1",
      title: "Salary discrepancy for NS-1001",
      target_type: "EMPLOYEE",
      target_id: "NS-1001",
      issue_type: "SALARY_MISMATCH",
      severity: "HIGH",
      status: "COMPLETED",
      model_used: "deterministic-fallback",
      used_fallback: true,
      investigation_summary: "Deterministic review confirmed salary mismatch.",
      evidence_references: ["ReconciliationResult:1"],
      recommended_actions: ["Sync approved compensation from Oracle HCM."],
      created_at: "2026-12-06T10:15:00Z",
    },
  ],
  sample_targets: [
    {
      label: "NS-1001 (SALARY_MISMATCH)",
      target_type: "EMPLOYEE",
      target_id: "NS-1001",
      issue_type: "SALARY_MISMATCH",
      title: "Investigate SALARY_MISMATCH for NS-1001",
    },
  ],
};

function renderDemoCenter() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <DemoCenterPage />
      </ToastProvider>
    </MemoryRouter>
  );
}

describe("DemoCenterPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Northstar context, stage statuses, and error retry", async () => {
    let failWorkflowOnce = true;
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/demo/workflow/") {
        if (failWorkflowOnce) {
          failWorkflowOnce = false;
          throw new Error("fail");
        }
        return { data: mockWorkflow };
      }
      return {
        data: {
          count: 1,
          next: null,
          previous: null,
          results: [
            {
              id: "rec-1",
              job: "job-1",
              employee_identifier: "NS-1001",
              mismatch_type: "SALARY_MISMATCH",
              field_name: "salary_amount",
              source_a_value: "100000",
              source_b_value: "110000",
              severity: "HIGH",
              resolution_status: "OPEN",
              details_json: {},
              created_at: "2026-12-06T10:10:00Z",
            },
          ],
        },
      };
    });
    renderDemoCenter();

    expect(await screen.findByText(/Unable to load Guided Demo Center/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Retry/i }));

    expect(await screen.findByText("Northstar Global Enterprises")).toBeInTheDocument();
    expect(screen.getByText("SYNTHETIC ENTERPRISE DEMO")).toBeInTheDocument();
    expect(screen.getByText("Deterministic Fallback (No Live LLM)")).toBeInTheDocument();
    expect(await screen.findByText("NS-1001")).toBeInTheDocument();
  });

  it("executes confirmation-guarded sync, retry, validation, reconciliation, investigation, and PDF download", async () => {
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/demo/workflow/") return { data: mockWorkflow };
      if (url === "/reports/pdf/executive-quality/") {
        return { data: new Blob(["%PDF-1.4"], { type: "application/pdf" }) };
      }
      return { data: { count: 0, next: null, previous: null, results: [] } };
    });

    const postSpy = vi.spyOn(apiClient, "post").mockImplementation(async (url: string) => {
      if (url.includes("/sync-async/")) {
        return { data: { duplicate_prevented: false, task: { status: "COMPLETED" } } };
      }
      if (url.includes("/retry/")) {
        return { data: { id: "exec-b", status: "SUCCESS" } };
      }
      if (url === "/validation-rules/run-scan/") {
        return { data: { records_scanned: 39800, failures_found: 3560 } };
      }
      if (url === "/reconciliation-jobs/run/") {
        return { data: { total_compared: 20400, mismatch_count: 3117 } };
      }
      if (url === "/investigations/") {
        return { data: { id: "inv-2", model_used: "deterministic-fallback" } };
      }
      return { data: {} };
    });

    renderDemoCenter();
    expect(await screen.findByText("Northstar Global Enterprises")).toBeInTheDocument();

    // Sync with confirmation dialog
    fireEvent.click(screen.getAllByRole("button", { name: /Sync Now/i })[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Start Synchronization/i }));
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith("/data-sources/src-a/sync-async/")
    );

    // Retry failed sync
    fireEvent.click(screen.getByRole("button", { name: /Retry Failed Sync/i }));
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith("/executions/exec-b/retry/")
    );

    // Validation with confirmation dialog
    fireEvent.click(screen.getByRole("button", { name: /Run Validation Scan/i }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: /Run Validation Scan/i,
      })
    );
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith("/validation-rules/run-scan/", {})
    );

    // Reconciliation with confirmation dialog
    fireEvent.click(screen.getByRole("button", { name: /Execute Reconciliation/i }));
    fireEvent.click(screen.getByRole("button", { name: /Run Reconciliation/i }));
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith("/reconciliation-jobs/run/", {
        source_a: "src-a",
        source_b: "src-b",
      })
    );

    // Launch AI investigation
    fireEvent.click(
      screen.getByRole("button", { name: /Investigate NS-1001/i })
    );
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith(
        "/investigations/",
        expect.objectContaining({ target_id: "NS-1001" })
      )
    );

    // Download Executive PDF
    const createObjUrl = vi
      .spyOn(window.URL, "createObjectURL")
      .mockReturnValue("blob:mock");
    const revokeObjUrl = vi
      .spyOn(window.URL, "revokeObjectURL")
      .mockImplementation(() => {});
    fireEvent.click(
      screen.getByRole("button", { name: /Generate & Download Executive PDF/i })
    );
    expect(
      await screen.findByText(/Executive PDF report generated and downloaded/i)
    ).toBeInTheDocument();
    createObjUrl.mockRestore();
    revokeObjUrl.mockRestore();
  });

  it("renders empty states when no sources or investigations exist", async () => {
    const emptyWorkflow: DemoWorkflowPayload = {
      ...mockWorkflow,
      sources: [],
      latest_reconciliation: null,
      recent_investigations: [],
      sample_targets: [],
      validation_breakdown: {
        total_evaluated: 0,
        open_failures: 0,
        by_severity: [],
        top_rules: [],
      },
    };
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/demo/workflow/") return { data: emptyWorkflow };
      return { data: { count: 0, next: null, previous: null, results: [] } };
    });

    renderDemoCenter();
    expect(
      await screen.findByText("No HR data sources configured")
    ).toBeInTheDocument();
    expect(
      screen.getByText(/No investigations created yet/i)
    ).toBeInTheDocument();
  });
});
