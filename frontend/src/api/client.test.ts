import axios, { AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig } from "axios";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AUTH_EXPIRED_EVENT, apiClient } from "./client";

describe("apiClient", () => {
  const originalAdapter = apiClient.defaults.adapter;

  afterEach(() => {
    apiClient.defaults.adapter = originalAdapter;
  });

  it("performs a successful GET request without auth header when no token exists", async () => {
    const adapter = vi.fn<AxiosAdapter>(async (config) => ({
      data: { ok: true },
      status: 200,
      statusText: "OK",
      headers: {},
      config,
    }));
    apiClient.defaults.adapter = adapter;

    const res = await apiClient.get<{ ok: boolean }>("/health/");

    expect(res.status).toBe(200);
    expect(res.data).toEqual({ ok: true });
    expect(adapter).toHaveBeenCalledTimes(1);
    const passedConfig = adapter.mock.calls[0][0];
    expect(passedConfig.headers.Authorization).toBeUndefined();
  });

  it("performs a successful POST request and attaches Bearer token from localStorage", async () => {
    localStorage.setItem("hcm_access_token", "access-token-123");
    const adapter = vi.fn<AxiosAdapter>(async (config) => ({
      data: { id: "ds-1", name: "Workday" },
      status: 201,
      statusText: "Created",
      headers: {},
      config,
    }));
    apiClient.defaults.adapter = adapter;

    const res = await apiClient.post("/data-sources/", { name: "Workday" });

    expect(res.status).toBe(201);
    expect(res.data).toEqual({ id: "ds-1", name: "Workday" });
    const passedConfig = adapter.mock.calls[0][0];
    expect(passedConfig.headers.Authorization).toBe("Bearer access-token-123");
    expect(passedConfig.headers["Content-Type"]).toBe("application/json");
  });

  it("refreshes token and retries original request on 401 Unauthorized", async () => {
    localStorage.setItem("hcm_access_token", "expired-token");
    localStorage.setItem("hcm_refresh_token", "valid-refresh-token");

    let callCount = 0;
    const adapter = vi.fn<AxiosAdapter>(async (config: InternalAxiosRequestConfig) => {
      callCount += 1;
      if (callCount === 1) {
        throw new AxiosError("Unauthorized", "ERR_BAD_REQUEST", config, undefined, {
          data: { detail: "Token expired" },
          status: 401,
          statusText: "Unauthorized",
          headers: {},
          config,
        });
      }
      return {
        data: { username: "alex.admin" },
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      };
    });
    apiClient.defaults.adapter = adapter;

    const postSpy = vi
      .spyOn(axios, "post")
      .mockResolvedValueOnce({ data: { access: "fresh-access-token" } });

    const res = await apiClient.get<{ username: string }>("/auth/me/");

    expect(postSpy).toHaveBeenCalledWith(
      expect.stringMatching(/\/auth\/refresh\/$/),
      { refresh: "valid-refresh-token" }
    );
    expect(localStorage.getItem("hcm_access_token")).toBe("fresh-access-token");
    expect(res.data).toEqual({ username: "alex.admin" });
    expect(adapter).toHaveBeenCalledTimes(2);
    expect(adapter.mock.calls[1][0].headers.Authorization).toBe(
      "Bearer fresh-access-token"
    );
  });

  it("clears tokens and rejects when 401 refresh fails", async () => {
    localStorage.setItem("hcm_access_token", "expired-token");
    localStorage.setItem("hcm_refresh_token", "bad-refresh-token");

    const adapter = vi.fn<AxiosAdapter>(async (config) => {
      throw new AxiosError("Unauthorized", "ERR_BAD_REQUEST", config, undefined, {
        data: { detail: "Token expired" },
        status: 401,
        statusText: "Unauthorized",
        headers: {},
        config,
      });
    });
    apiClient.defaults.adapter = adapter;

    vi.spyOn(axios, "post").mockRejectedValueOnce(new Error("Invalid refresh"));

    await expect(apiClient.get("/auth/me/")).rejects.toThrow();
    expect(localStorage.getItem("hcm_access_token")).toBeNull();
    expect(localStorage.getItem("hcm_refresh_token")).toBeNull();
  });

  it("propagates 500 server errors without attempting token refresh", async () => {
    localStorage.setItem("hcm_refresh_token", "valid-refresh-token");
    const adapter = vi.fn<AxiosAdapter>(async (config) => {
      throw new AxiosError("Server Error", "ERR_BAD_RESPONSE", config, undefined, {
        data: { detail: "Internal server error" },
        status: 500,
        statusText: "Internal Server Error",
        headers: {},
        config,
      });
    });
    apiClient.defaults.adapter = adapter;
    const postSpy = vi.spyOn(axios, "post");

    await expect(apiClient.get("/employees/")).rejects.toThrow("Server Error");
    expect(postSpy).not.toHaveBeenCalled();
  });

  it("propagates network failures cleanly", async () => {
    const adapter = vi.fn<AxiosAdapter>(async (config) => {
      throw new AxiosError("Network Error", "ERR_NETWORK", config);
    });
    apiClient.defaults.adapter = adapter;

    await expect(apiClient.get("/employees/")).rejects.toThrow("Network Error");
  });

  it("handles unexpected non-JSON / invalid response payloads", async () => {
    const adapter = vi.fn<AxiosAdapter>(async (config) => ({
      data: "<html>502 Bad Gateway</html>",
      status: 200,
      statusText: "OK",
      headers: {},
      config,
    }));
    apiClient.defaults.adapter = adapter;

    const res = await apiClient.get<string>("/employees/");
    expect(typeof res.data).toBe("string");
    expect(res.data).toContain("502 Bad Gateway");
  });

  it("deduplicates simultaneous 401 refreshes and stores rotated refresh token", async () => {
    localStorage.setItem("hcm_access_token", "expired-access");
    localStorage.setItem("hcm_refresh_token", "old-refresh");

    const adapter = vi.fn<AxiosAdapter>(async (config: InternalAxiosRequestConfig) => {
      if (config.headers.Authorization === "Bearer expired-access") {
        throw new AxiosError("Unauthorized", "ERR_BAD_REQUEST", config, undefined, {
          data: { detail: "Token expired" },
          status: 401,
          statusText: "Unauthorized",
          headers: {},
          config,
        });
      }
      return {
        data: { ok: true, url: config.url },
        status: 200,
        statusText: "OK",
        headers: {},
        config,
      };
    });
    apiClient.defaults.adapter = adapter;

    const postSpy = vi.spyOn(axios, "post").mockResolvedValueOnce({
      data: { access: "rotated-access", refresh: "rotated-refresh" },
    });

    const [r1, r2] = await Promise.all([
      apiClient.get("/employees/"),
      apiClient.get("/data-sources/"),
    ]);

    expect(postSpy).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem("hcm_access_token")).toBe("rotated-access");
    expect(localStorage.getItem("hcm_refresh_token")).toBe("rotated-refresh");
    expect(r1.status).toBe(200);
    expect(r2.status).toBe(200);
  });

  it("emits auth-expired event and clears tokens on simultaneous failed refreshes", async () => {
    localStorage.setItem("hcm_access_token", "expired-access");
    localStorage.setItem("hcm_refresh_token", "invalid-refresh");

    const adapter = vi.fn<AxiosAdapter>(async (config: InternalAxiosRequestConfig) => {
      throw new AxiosError("Unauthorized", "ERR_BAD_REQUEST", config, undefined, {
        data: { detail: "Token expired" },
        status: 401,
        statusText: "Unauthorized",
        headers: {},
        config,
      });
    });
    apiClient.defaults.adapter = adapter;

    const expiredListener = vi.fn();
    window.addEventListener(AUTH_EXPIRED_EVENT, expiredListener);

    const postSpy = vi
      .spyOn(axios, "post")
      .mockRejectedValueOnce(new Error("Refresh token expired"));

    const results = await Promise.allSettled([
      apiClient.get("/employees/"),
      apiClient.get("/data-sources/"),
    ]);

    window.removeEventListener(AUTH_EXPIRED_EVENT, expiredListener);
    expect(postSpy).toHaveBeenCalledTimes(1);
    expect(results.every((r) => r.status === "rejected")).toBe(true);
    expect(localStorage.getItem("hcm_access_token")).toBeNull();
    expect(localStorage.getItem("hcm_refresh_token")).toBeNull();
    expect(expiredListener).toHaveBeenCalled();
  });
});
