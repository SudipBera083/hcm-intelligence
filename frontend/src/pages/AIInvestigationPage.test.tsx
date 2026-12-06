import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { renderWithProviders } from "../test/testUtils";
import { AIInvestigationPage } from "./AIInvestigationPage";

const mockInvestigationItem = {
  id: "inv-1",
  title: "Salary mismatch for EMP-1002",
  issue_type: "SALARY_MISMATCH",
  model_used: "deterministic-evidence-analyzer",
  severity: "HIGH",
  confidence: "HIGH",
  status: "AI_DISABLED",
  investigation_summary: "Deterministic comparison found compensation drift.",
  prompt_summary: "Investigate salary mismatch",
  confirmed_facts_json: ["Workday reports 138000; Oracle reports 145000."],
  possible_causes_json: ["Payroll sync lagged behind HRIS promotion."],
  recommended_actions_json: ["Verify effective date in Oracle HCM."],
  evidence_references_json: ["reconciliation:rec-1"],
  created_at: "2026-12-06T08:00:00Z",
};

describe("AIInvestigationPage", () => {
  it("renders investigation history and submits a new deterministic investigation", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { count: 1, results: [mockInvestigationItem] },
    });
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: mockInvestigationItem,
    });

    renderWithProviders(<AIInvestigationPage />);

    expect(await screen.findByText("Salary mismatch for EMP-1002")).toBeInTheDocument();
    expect(
      screen.getByText("Workday reports 138000; Oracle reports 145000.")
    ).toBeInTheDocument();

    fireEvent.change(
      screen.getByPlaceholderText("Investigation title (e.g., Salary mismatch for EMP-1002)"),
      { target: { value: "Investigate EMP-1002" } }
    );
    fireEvent.change(
      screen.getByPlaceholderText("Describe the validation failure or integration discrepancy..."),
      { target: { value: "Check compensation drift" } }
    );
    fireEvent.click(screen.getByRole("button", { name: "Run Investigation" }));

    expect(
      await screen.findByText(
        "Deterministic evidence analysis completed (Gemini API key not configured)."
      )
    ).toBeInTheDocument();
    expect(postSpy).toHaveBeenCalledWith(
      "/investigations/",
      expect.objectContaining({
        title: "Investigate EMP-1002",
        prompt_summary: "Check compensation drift",
      })
    );
  });

  it("renders empty state when investigation history is empty and clears it after submission", async () => {
    let investigations: Array<typeof mockInvestigationItem> = [];
    vi.spyOn(apiClient, "get").mockImplementation(async () => ({
      data: { count: investigations.length, results: investigations },
    }));
    vi.spyOn(apiClient, "post").mockImplementationOnce(async () => {
      investigations = [mockInvestigationItem];
      return { data: mockInvestigationItem };
    });

    renderWithProviders(<AIInvestigationPage />);

    expect(await screen.findByText("No AI investigations yet")).toBeInTheDocument();

    fireEvent.change(
      screen.getByPlaceholderText("Investigation title (e.g., Salary mismatch for EMP-1002)"),
      { target: { value: "Salary mismatch for EMP-1002" } }
    );
    fireEvent.change(
      screen.getByPlaceholderText("Describe the validation failure or integration discrepancy..."),
      { target: { value: "Check compensation drift" } }
    );
    fireEvent.click(screen.getByRole("button", { name: "Run Investigation" }));

    expect(await screen.findByText("Salary mismatch for EMP-1002")).toBeInTheDocument();
    expect(screen.queryByText("No AI investigations yet")).not.toBeInTheDocument();
  });

  it("shows error toast when investigation submission fails", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({
      data: { count: 0, results: [] },
    });
    vi.spyOn(apiClient, "post").mockRejectedValueOnce(new Error("Server error"));

    renderWithProviders(<AIInvestigationPage />);

    fireEvent.change(
      screen.getByPlaceholderText("Investigation title (e.g., Salary mismatch for EMP-1002)"),
      { target: { value: "Broken check" } }
    );
    fireEvent.change(
      screen.getByPlaceholderText("Describe the validation failure or integration discrepancy..."),
      { target: { value: "Details" } }
    );
    fireEvent.click(screen.getByRole("button", { name: "Run Investigation" }));

    expect(await screen.findByText("Failed to run investigation.")).toBeInTheDocument();
  });
});
