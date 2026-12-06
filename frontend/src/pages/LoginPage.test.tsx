import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import { mockUser, renderWithProviders } from "../test/testUtils";
import { LoginPage } from "./LoginPage";

describe("LoginPage", () => {
  it("populates demo credentials and signs in successfully", async () => {
    vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: { access: "acc-1", refresh: "ref-1" },
    });
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({ data: mockUser });

    renderWithProviders(<LoginPage />);

    fireEvent.click(screen.getByRole("button", { name: "Use demo account" }));
    expect(screen.getByPlaceholderText("demo")).toHaveValue("demo");
    fireEvent.change(screen.getByPlaceholderText("••••••••"), {
      target: { value: "LocalTestPass123!" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => {
      expect(screen.getByText("Signed in to HCM Intelligence.")).toBeInTheDocument();
    });
    expect(localStorage.getItem("hcm_access_token")).toBe("acc-1");
  });

  it("displays an error message when sign in fails", async () => {
    vi.spyOn(apiClient, "post").mockRejectedValueOnce(new Error("401"));

    renderWithProviders(<LoginPage />);

    fireEvent.change(screen.getByPlaceholderText("demo"), { target: { value: "wronguser" } });
    fireEvent.change(screen.getByPlaceholderText("••••••••"), {
      target: { value: "WrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign In" }));

    expect(await screen.findByText("Invalid username or password.")).toBeInTheDocument();
  });

  it("switches to registration mode and creates an organization workspace", async () => {
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: { user: mockUser, access: "reg-acc", refresh: "reg-ref" },
    });

    renderWithProviders(<LoginPage />);

    fireEvent.click(screen.getByRole("button", { name: "Create new organization" }));
    expect(screen.getByRole("button", { name: "Create Organization" })).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Acme HR Tech"), {
      target: { value: "Acme HR Tech" },
    });
    fireEvent.change(screen.getByPlaceholderText("alex@company.com"), {
      target: { value: "alex@example.test" },
    });
    fireEvent.change(screen.getByPlaceholderText("demo"), { target: { value: "alex.admin" } });
    fireEvent.change(screen.getByPlaceholderText("••••••••"), {
      target: { value: "Password123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create Organization" }));

    await waitFor(() => {
      expect(screen.getByText("Organization workspace created.")).toBeInTheDocument();
    });
    expect(postSpy).toHaveBeenCalledWith("/auth/register/", {
      username: "alex.admin",
      email: "alex@example.test",
      password: "Password123!",
      organization_name: "Acme HR Tech",
    });
  });
});
