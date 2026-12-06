import type {
  LoginRequest,
  LoginResponse,
  RegisterRequest,
  RegisterResponse,
  TokenRefreshResponse,
  User,
} from "../types/api";
import { apiClient } from "./client";

export async function login(payload: LoginRequest): Promise<LoginResponse> {
  const res = await apiClient.post<LoginResponse>("/auth/login/", payload);
  return res.data;
}

export async function register(payload: RegisterRequest): Promise<RegisterResponse> {
  const res = await apiClient.post<RegisterResponse>("/auth/register/", payload);
  return res.data;
}

export async function fetchCurrentUser(signal?: AbortSignal): Promise<User> {
  const res = signal
    ? await apiClient.get<User>("/auth/me/", { signal })
    : await apiClient.get<User>("/auth/me/");
  return res.data;
}

export async function refreshToken(refresh: string): Promise<TokenRefreshResponse> {
  const res = await apiClient.post<TokenRefreshResponse>("/auth/refresh/", {
    refresh,
  });
  return res.data;
}

export async function logout(refresh: string): Promise<void> {
  await apiClient.post("/auth/logout/", { refresh });
}
