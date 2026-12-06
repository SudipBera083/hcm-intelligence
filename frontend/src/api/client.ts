import axios, { type InternalAxiosRequestConfig } from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

export const AUTH_EXPIRED_EVENT = "hcm:auth-expired";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

let refreshPromise: Promise<string> | null = null;

function clearStoredTokens() {
  localStorage.removeItem("hcm_access_token");
  localStorage.removeItem("hcm_refresh_token");
}

function notifyAuthExpired() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT));
  }
}

async function performTokenRefresh(): Promise<string> {
  const refresh = localStorage.getItem("hcm_refresh_token");
  if (!refresh) {
    throw new Error("Missing refresh token");
  }

  const res = await axios.post<{ access: string; refresh?: string }>(
    `${API_BASE_URL}/auth/refresh/`,
    { refresh }
  );
  localStorage.setItem("hcm_access_token", res.data.access);
  if (res.data.refresh) {
    localStorage.setItem("hcm_refresh_token", res.data.refresh);
  }
  return res.data.access;
}

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("hcm_access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config as
      | (InternalAxiosRequestConfig & { _retry?: boolean })
      | undefined;

    if (
      error.response?.status === 401 &&
      originalRequest &&
      !originalRequest._retry
    ) {
      originalRequest._retry = true;
      const refresh = localStorage.getItem("hcm_refresh_token");
      if (refresh) {
        try {
          if (!refreshPromise) {
            refreshPromise = performTokenRefresh().finally(() => {
              refreshPromise = null;
            });
          }
          const newAccessToken = await refreshPromise;
          originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
          return apiClient(originalRequest);
        } catch {
          clearStoredTokens();
          notifyAuthExpired();
        }
      } else {
        clearStoredTokens();
        notifyAuthExpired();
      }
    }
    return Promise.reject(error);
  }
);
