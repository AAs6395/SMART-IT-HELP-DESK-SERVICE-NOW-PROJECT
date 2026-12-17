import React, { createContext, useContext, useEffect, useState } from "react";
import { api, User } from "@/lib/api";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (payload: { name: string; email: string; password: string; department?: string; phone?: string }) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = localStorage.getItem("resolvedesk_access_token");
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .get<User>("/auth/me")
      .then((res) => setUser(res.data))
      .catch(() => {
        localStorage.removeItem("resolvedesk_access_token");
        localStorage.removeItem("resolvedesk_refresh_token");
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.post("/auth/login", { email, password });
    localStorage.setItem("resolvedesk_access_token", res.data.access_token);
    localStorage.setItem("resolvedesk_refresh_token", res.data.refresh_token);
    setUser(res.data.user);
    return res.data.user as User;
  };

  const register = async (payload: { name: string; email: string; password: string; department?: string; phone?: string }) => {
    const res = await api.post("/auth/register", payload);
    localStorage.setItem("resolvedesk_access_token", res.data.access_token);
    localStorage.setItem("resolvedesk_refresh_token", res.data.refresh_token);
    setUser(res.data.user);
    return res.data.user as User;
  };

  const logout = () => {
    localStorage.removeItem("resolvedesk_access_token");
    localStorage.removeItem("resolvedesk_refresh_token");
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
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
