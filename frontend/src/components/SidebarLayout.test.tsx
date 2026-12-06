import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { AuthProvider } from "../context/AuthContext";
import { ThemeProvider } from "../context/ThemeContext";
import { mockUser } from "../test/testUtils";
import { SidebarLayout } from "./SidebarLayout";

describe("SidebarLayout", () => {
  it("renders semantic navigation with aria-current, user/org info, theme toggle, and logout", async () => {
    localStorage.setItem("hcm_access_token", "valid-token");
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({ data: mockUser });

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <ThemeProvider>
          <AuthProvider>
            <SidebarLayout>
              <div>Dashboard Body</div>
            </SidebarLayout>
          </AuthProvider>
        </ThemeProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Acme HR Tech")).toBeInTheDocument();
    });

    expect(
      screen.getByRole("navigation", { name: "Main navigation" })
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByText("Alex Morgan")).toBeInTheDocument();
    expect(screen.getByText("ADMIN")).toBeInTheDocument();
    expect(screen.getByText("Dashboard Body")).toBeInTheDocument();

    const dashboardLink = screen.getByRole("link", { name: "Dashboard" });
    expect(dashboardLink).toHaveAttribute("aria-current", "page");

    const dataSourcesLink = screen.getByRole("link", { name: "Data Sources" });
    expect(dataSourcesLink).not.toHaveAttribute("aria-current", "page");
    fireEvent.click(dataSourcesLink);
    expect(dataSourcesLink).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("heading", { name: "Data Sources" })).toBeInTheDocument();

    const themeBtn = screen.getByRole("button", { name: "Toggle theme" });
    fireEvent.click(themeBtn);
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(localStorage.getItem("hcm_access_token")).toBeNull();
  });
});
