import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { mockDataSource, renderWithProviders } from "../test/testUtils";
import { DataSourcesPage } from "./DataSourcesPage";

describe("DataSourcesPage", () => {
  it("shows loading state then renders data sources", async () => {
    let resolveGet!: (value: unknown) => void;
    vi.spyOn(apiClient, "get").mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveGet = resolve;
        })
    );

    const { container } = renderWithProviders(<DataSourcesPage />);
    expect(container.querySelectorAll(".animate-pulse").length).toBeGreaterThan(0);

    resolveGet({ data: { count: 1, results: [mockDataSource] } });

    expect(await screen.findByText("Workday Production")).toBeInTheDocument();
    expect(screen.getByText("CONNECTED")).toBeInTheDocument();
  });

  it("renders empty state when no data sources exist", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({
      data: { count: 0, results: [] },
    });

    renderWithProviders(<DataSourcesPage />);

    expect(await screen.findByText("No data sources registered")).toBeInTheDocument();
  });

  it("shows error toast when loading data sources fails", async () => {
    vi.spyOn(apiClient, "get").mockRejectedValueOnce(new Error("Network error"));

    renderWithProviders(<DataSourcesPage />);

    expect(await screen.findByText("Failed to load data sources.")).toBeInTheDocument();
  });

  it("handles test connection, 409 sync conflict, and registering a new data source", async () => {
    vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { count: 1, results: [mockDataSource] },
    });
    const postSpy = vi
      .spyOn(apiClient, "post")
      .mockResolvedValueOnce({
        data: { success: true, connection_status: "CONNECTED", message: "Connection verified." },
      })
      .mockRejectedValueOnce({ response: { status: 409 } })
      .mockResolvedValueOnce({ data: mockDataSource });

    renderWithProviders(<DataSourcesPage />);
    expect(await screen.findByText("Workday Production")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^test$/i }));
    expect(await screen.findByText("Connection verified.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /sync now/i }));
    expect(
      await screen.findByText("A synchronization task is already in progress for this source.")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /register data source/i }));
    fireEvent.change(screen.getByPlaceholderText("e.g., Oracle Fusion HCM Production"), {
      target: { value: "BambooHR Sandbox" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Register" }));

    await waitFor(() => {
      expect(screen.getByText("Data source registered.")).toBeInTheDocument();
    });
    expect(postSpy).toHaveBeenCalledWith(
      "/data-sources/",
      expect.objectContaining({ name: "BambooHR Sandbox" })
    );
  });
});
