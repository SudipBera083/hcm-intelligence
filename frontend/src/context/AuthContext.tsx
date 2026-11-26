import React, { createContext, useContext, useEffect, useState } from "react";
import { apiClient } from "../api/client";
import type { User } from "../types/api";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (payload: {
    username: string;
    email: string;
    password: string;
    organization_name: string;
  }) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchMe = async () => {
    const token = localStorage.getItem("hcm_access_token");
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const res = await apiClient.get<User>("/auth/me/");
      setUser(res.data);
    } catch {
      localStorage.removeItem("hcm_access_token");
      localStorage.removeItem("hcm_refresh_token");
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMe();
  }, []);

  const login = async (username: string, password: string) => {
    const res = await apiClient.post<{ access: string; refresh: string }>(
      "/auth/login/",
      { username, password }
    );
    localStorage.setItem("hcm_access_token", res.data.access);
    localStorage.setItem("hcm_refresh_token", res.data.refresh);
    const me = await apiClient.get<User>("/auth/me/");
    setUser(me.data);
  };

  const register = async (payload: {
    username: string;
    email: string;
    password: string;
    organization_name: string;
  }) => {
    const res = await apiClient.post<{
      user: User;
      access: string;
      refresh: string;
    }>("/auth/register/", payload);
    localStorage.setItem("hcm_access_token", res.data.access);
    localStorage.setItem("hcm_refresh_token", res.data.refresh);
    setUser(res.data.user);
  };

  const logout = () => {
    localStorage.removeItem("hcm_access_token");
    localStorage.removeItem("hcm_refresh_token");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
