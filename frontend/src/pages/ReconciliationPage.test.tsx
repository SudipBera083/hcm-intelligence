import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { mockDataSource, renderWithProviders } from "../test/testUtils";
import { ReconciliationPage } from "./ReconciliationPage";

const mockReconciliationItem = {
  id: "rec-1",
  employee_identifier: "EMP-1002",
  mismatch_type: "SALARY_MISMATCH",
  field_name: "salary_amount",
  source_a_value: "138000",
  source_b_value: "145000",
  severity: "HIGH",
  status: "OPEN",
};

describe("ReconciliationPage", () => {
  it("renders mismatches, validates source selection, and runs reconciliation", async () => {
    const secondSource = { ...mockDataSource, id: "ds-2", name: "Oracle Fusion" };
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/data-sources/") {
        return { data: { count: 2, results: [mockDataSource, secondSource] } };
      }
      return { data: { count: 1, results: [mockReconciliationItem] } };
    });
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: { total_compared: 100, mismatch_count: 1 },
    });

    renderWithProviders(<ReconciliationPage />);

    expect(await screen.findByText("EMP-1002")).toBeInTheDocument();
    expect(screen.getByText("salary_amount")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /run reconciliation/i }));
    expect(
      await screen.findByText("Reconciliation completed: 100 compared, 1 mismatched records.")
    ).toBeInTheDocument();
    expect(postSpy).toHaveBeenCalledWith("/reconciliation-jobs/run/", {
      source_a: "ds-1",
      source_b: "ds-2",
    });
  });

  it("renders empty state and rejects identical sources", async () => {
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/data-sources/") {
        return { data: { count: 1, results: [mockDataSource] } };
      }
      return { data: { count: 0, results: [] } };
    });

    renderWithProviders(<ReconciliationPage />);
    expect(await screen.findByText("No reconciliation mismatches")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /run reconciliation/i }));
    expect(
      await screen.findByText("Select two different data sources to reconcile.")
    ).toBeInTheDocument();
  });
});
