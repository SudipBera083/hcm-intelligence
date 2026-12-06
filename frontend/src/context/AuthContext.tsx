import React, { createContext, useContext, useEffect, useState } from "react";
import {
  fetchCurrentUser,
  login as loginRequest,
  logout as logoutRequest,
  register as registerRequest,
} from "../api/auth";
import { AUTH_EXPIRED_EVENT } from "../api/client";
import type { RegisterRequest, User } from "../types/api";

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
  const [loading, setLoading] = useState(() =>
    Boolean(localStorage.getItem("hcm_access_token"))
  );

  useEffect(() => {
    const handleAuthExpired = () => {
      setUser(null);
      setLoading(false);
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
    return () => {
      window.removeEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
    };
  }, []);

  useEffect(() => {
    const token = localStorage.getItem("hcm_access_token");
    if (!token) return;

    const controller = new AbortController();
    fetchCurrentUser(controller.signal)
      .then((currentUser) => {
        if (!controller.signal.aborted) setUser(currentUser);
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        localStorage.removeItem("hcm_access_token");
        localStorage.removeItem("hcm_refresh_token");
        setUser(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => {
      controller.abort();
    };
  }, []);

  const login = async (username: string, password: string) => {
    const tokens = await loginRequest({ username, password });
    localStorage.setItem("hcm_access_token", tokens.access);
    localStorage.setItem("hcm_refresh_token", tokens.refresh);
    const me = await fetchCurrentUser();
    setUser(me);
  };

  const register = async (payload: RegisterRequest) => {
    const res = await registerRequest(payload);
    localStorage.setItem("hcm_access_token", res.access);
    localStorage.setItem("hcm_refresh_token", res.refresh);
    setUser(res.user);
  };

  const logout = () => {
    const refresh = localStorage.getItem("hcm_refresh_token");
    localStorage.removeItem("hcm_access_token");
    localStorage.removeItem("hcm_refresh_token");
    setUser(null);
    if (refresh) {
      void logoutRequest(refresh).catch(() => {});
    }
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
