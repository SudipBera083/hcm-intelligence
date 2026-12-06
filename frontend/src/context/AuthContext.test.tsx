import { useState } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AUTH_EXPIRED_EVENT, apiClient } from "../api/client";
import { mockUser } from "../test/testUtils";
import { AuthProvider, useAuth } from "./AuthContext";

function AuthConsumer() {
  const { user, loading, login, register, logout } = useAuth();
  const [regError, setRegError] = useState("");

  const handleRegister = async () => {
    setRegError("");
    try {
      await register({
        username: "alex.admin",
        email: "alex@example.test",
        password: "Password123!",
        organization_name: "Acme HR Tech",
      });
    } catch (err) {
      setRegError(err instanceof Error ? err.message : "Registration failed");
    }
  };

  return (
    <div>
      <div data-testid="loading">{loading ? "loading" : "ready"}</div>
      <div data-testid="username">{user ? user.username : "anonymous"}</div>
      <div data-testid="reg-error">{regError}</div>
      <button onClick={() => void login("alex.admin", "Password123!").catch(() => {})}>
        Trigger Login
      </button>
      <button onClick={() => void handleRegister()}>Trigger Register</button>
      <button onClick={logout}>Trigger Logout</button>
    </div>
  );
}

describe("AuthContext", () => {
  it("starts unauthenticated and ready when no access token is stored", () => {
    const getSpy = vi.spyOn(apiClient, "get");

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    expect(screen.getByTestId("loading")).toHaveTextContent("ready");
    expect(screen.getByTestId("username")).toHaveTextContent("anonymous");
    expect(getSpy).not.toHaveBeenCalled();
  });

  it("loads user profile on mount when an access token exists", async () => {
    localStorage.setItem("hcm_access_token", "valid-token");
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({ data: mockUser });

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("loading")).toHaveTextContent("ready");
    });
    expect(screen.getByTestId("username")).toHaveTextContent("alex.admin");
  });

  it("clears tokens when /auth/me/ returns unauthorized on mount", async () => {
    localStorage.setItem("hcm_access_token", "stale-token");
    localStorage.setItem("hcm_refresh_token", "stale-refresh");
    vi.spyOn(apiClient, "get").mockRejectedValueOnce(new Error("401 Unauthorized"));

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("loading")).toHaveTextContent("ready");
    });
    expect(screen.getByTestId("username")).toHaveTextContent("anonymous");
    expect(localStorage.getItem("hcm_access_token")).toBeNull();
    expect(localStorage.getItem("hcm_refresh_token")).toBeNull();
  });

  it("stores tokens and sets user on successful login, then clears on logout", async () => {
    vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: { access: "new-access", refresh: "new-refresh" },
    });
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({ data: mockUser });

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: "Trigger Login" }));

    await waitFor(() => {
      expect(screen.getByTestId("username")).toHaveTextContent("alex.admin");
    });
    expect(localStorage.getItem("hcm_access_token")).toBe("new-access");
    expect(localStorage.getItem("hcm_refresh_token")).toBe("new-refresh");

    fireEvent.click(screen.getByRole("button", { name: "Trigger Logout" }));
    expect(screen.getByTestId("username")).toHaveTextContent("anonymous");
    expect(localStorage.getItem("hcm_access_token")).toBeNull();
    expect(localStorage.getItem("hcm_refresh_token")).toBeNull();
  });

  it("does not store tokens or set user when login fails", async () => {
    vi.spyOn(apiClient, "post").mockRejectedValueOnce(new Error("Invalid credentials"));

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: "Trigger Login" }));

    await waitFor(() => {
      expect(screen.getByTestId("username")).toHaveTextContent("anonymous");
    });
    expect(localStorage.getItem("hcm_access_token")).toBeNull();
  });

  it("registers user, stores tokens, and updates auth state on success", async () => {
    const postSpy = vi.spyOn(apiClient, "post").mockResolvedValueOnce({
      data: { user: mockUser, access: "reg-access", refresh: "reg-refresh" },
    });

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: "Trigger Register" }));

    await waitFor(() => {
      expect(screen.getByTestId("username")).toHaveTextContent("alex.admin");
    });
    expect(postSpy).toHaveBeenCalledWith("/auth/register/", {
      username: "alex.admin",
      email: "alex@example.test",
      password: "Password123!",
      organization_name: "Acme HR Tech",
    });
    expect(localStorage.getItem("hcm_access_token")).toBe("reg-access");
    expect(localStorage.getItem("hcm_refresh_token")).toBe("reg-refresh");
  });

  it("propagates registration errors without setting tokens or user state", async () => {
    vi.spyOn(apiClient, "post").mockRejectedValueOnce(new Error("Organization slug exists"));

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    fireEvent.click(screen.getByRole("button", { name: "Trigger Register" }));

    await waitFor(() => {
      expect(screen.getByTestId("reg-error")).toHaveTextContent("Organization slug exists");
    });
    expect(screen.getByTestId("username")).toHaveTextContent("anonymous");
    expect(localStorage.getItem("hcm_access_token")).toBeNull();
    expect(localStorage.getItem("hcm_refresh_token")).toBeNull();
  });

  it("synchronizes auth state to anonymous when auth-expired event is emitted", async () => {
    localStorage.setItem("hcm_access_token", "valid-token");
    vi.spyOn(apiClient, "get").mockResolvedValueOnce({ data: mockUser });

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId("username")).toHaveTextContent("alex.admin");
    });

    window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT));

    await waitFor(() => {
      expect(screen.getByTestId("username")).toHaveTextContent("anonymous");
    });
  });
});
