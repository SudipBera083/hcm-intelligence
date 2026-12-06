import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { renderWithProviders } from "../test/testUtils";
import { ValidationPage } from "./ValidationPage";

const mockValidationItem = {
  id: "val-1",
  employee_identifier: "EMP-1004",
  rule_code: "VAL-004",
  rule_name: "Email Format",
  severity: "HIGH",
  error_description: "Invalid email format",
  data_source_name: "Workday Production",
  status: "OPEN",
};

describe("ValidationPage", () => {
  it("renders validation failures, runs scan, and updates status", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { count: 1, results: [mockValidationItem] },
    });
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: { records_scanned: 50, failures_found: 1 },
    });
    const patchSpy = vi.spyOn(apiClient, "patch").mockResolvedValueOnce({ data: {} });

    renderWithProviders(<ValidationPage />);

    expect(await screen.findByText("EMP-1004")).toBeInTheDocument();
    expect(screen.getByText(/VAL-004/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /run validation scan/i }));
    expect(
      await screen.findByText("Scanned 50 records: 1 violations found.")
    ).toBeInTheDocument();
    expect(postSpy).toHaveBeenCalledWith("/validation-rules/run-scan/", {});

    fireEvent.click(screen.getByRole("button", { name: "Ack" }));
    expect(await screen.findByText("Marked as ACKNOWLEDGED.")).toBeInTheDocument();
    expect(patchSpy).toHaveBeenCalledWith("/validation-results/val-1/", {
      status: "ACKNOWLEDGED",
    });
  });

  it("renders empty state and handles scan failure", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({
      data: { count: 0, results: [] },
    });
    vi.spyOn(apiClient, "post").mockRejectedValueOnce(new Error("Scan error"));

    renderWithProviders(<ValidationPage />);
    expect(await screen.findByText("No validation failures")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /run validation scan/i }));
    expect(await screen.findByText("Validation scan failed.")).toBeInTheDocument();
  });
});
