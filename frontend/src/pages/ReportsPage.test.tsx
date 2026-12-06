import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { renderWithProviders } from "../test/testUtils";
import { ReportsPage } from "./ReportsPage";

describe("ReportsPage", () => {
  it("renders report cards, exports CSV, and handles export failure", async () => {
    const getSpy = vi
      .spyOn(apiClient, "get")
      .mockResolvedValueOnce({ data: "id,name\n1,Maya" })
      .mockRejectedValueOnce(new Error("Export error"));

    if (!window.URL.createObjectURL) {
      Object.defineProperty(window.URL, "createObjectURL", {
        writable: true,
        value: vi.fn(() => "blob:mock-url"),
      });
    } else {
      vi.spyOn(window.URL, "createObjectURL").mockReturnValue("blob:mock-url");
    }
    if (!window.URL.revokeObjectURL) {
      Object.defineProperty(window.URL, "revokeObjectURL", {
        writable: true,
        value: vi.fn(),
      });
    } else {
      vi.spyOn(window.URL, "revokeObjectURL").mockImplementation(() => {});
    }
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    renderWithProviders(<ReportsPage />);

    expect(
      screen.getByText("Executive Data Quality & Employee Export")
    ).toBeInTheDocument();
    expect(screen.getByText("AI Investigation Report")).toBeInTheDocument();

    const csvButtons = screen.getAllByRole("button", { name: /export csv/i });
    fireEvent.click(csvButtons[0]);

    await waitFor(() => {
      expect(screen.getByText("Exported employees_report.csv")).toBeInTheDocument();
    });
    expect(getSpy).toHaveBeenCalledWith("/reports/export/employees/", {
      responseType: "blob",
    });

    const pdfButtons = screen.getAllByRole("button", { name: /export pdf/i });
    fireEvent.click(pdfButtons[0]);
    expect(await screen.findByText("Failed to export report.")).toBeInTheDocument();
  });
});
