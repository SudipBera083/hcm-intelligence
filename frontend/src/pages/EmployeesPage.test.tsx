import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { mockDataSource, mockEmployee, renderWithProviders } from "../test/testUtils";
import { EmployeesPage } from "./EmployeesPage";

describe("EmployeesPage", () => {
  it("renders employee records and opens detail modal on row click", async () => {
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/data-sources/") {
        return { data: { count: 1, results: [mockDataSource] } };
      }
      if (url === "/employees/") {
        return {
          data: {
            count: 1,
            results: [{ ...mockEmployee, open_validation_issues: 2 }],
          },
        };
      }
      if (url === "/employees/emp-1/") {
        return {
          data: {
            ...mockEmployee,
            open_validation_issues: 2,
            assignments: [],
            validation_results: [],
          },
        };
      }
      return { data: {} };
    });

    renderWithProviders(<EmployeesPage />);

    expect(await screen.findByText("Maya Lin")).toBeInTheDocument();
    expect(screen.getByText("EMP-1001")).toBeInTheDocument();
    expect(screen.getByText("2 open")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Maya Lin"));

    expect(await screen.findByText("maya.lin@example.test")).toBeInTheDocument();
    expect(screen.getByText("No assignments recorded.")).toBeInTheDocument();
  });

  it("renders empty state when no employees match filters", async () => {
    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/data-sources/") return { data: { count: 0, results: [] } };
      return { data: { count: 0, results: [] } };
    });

    renderWithProviders(<EmployeesPage />);

    expect(
      await screen.findByText("No employee records match your filters")
    ).toBeInTheDocument();
  });

  it("shows error toast when fetching employees fails and passes search/status filters", async () => {
    const getSpy = vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/data-sources/") return { data: { count: 0, results: [] } };
      if (url === "/employees/") throw new Error("Server error");
      return { data: {} };
    });

    renderWithProviders(<EmployeesPage />);

    expect(await screen.findByText("Failed to fetch employee records.")).toBeInTheDocument();

    fireEvent.change(
      screen.getByPlaceholderText("Search by employee ID, name, email, department..."),
      { target: { value: "Maya" } }
    );
    fireEvent.change(screen.getByDisplayValue("All Statuses"), {
      target: { value: "ACTIVE" },
    });

    await waitFor(() => {
      expect(getSpy).toHaveBeenCalledWith(
        "/employees/",
        expect.objectContaining({
          params: expect.objectContaining({
            page: 1,
            search: "Maya",
            employment_status: "ACTIVE",
          }),
        })
      );
    });
  });
});
