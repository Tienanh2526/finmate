"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { apiGetMe, apiLogin, apiLogout, type AdminRole } from './api';
import type { Role } from './types';

interface AuthContextValue {
  role: Role | null;
  adminRole: AdminRole | null;
  fullName: string | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<Role>;
  logout: () => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [role, setRole] = useState<Role | null>(null);
  const [adminRole, setAdminRole] = useState<AdminRole | null>(null);
  const [fullName, setFullName] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  const refreshMe = async () => {
    try {
      const me = await apiGetMe();
      setRole(me.role);
      setAdminRole(me.admin_role);
      setFullName(me.full_name);
    } catch {
      setRole(null);
      setAdminRole(null);
      setFullName(null);
    }
  };

  useEffect(() => {
    refreshMe().finally(() => setReady(true));
  }, []);

  const login = async (email: string, password: string) => {
    const user = await apiLogin(email, password);
    setRole(user.role);
    setAdminRole(user.admin_role);
    setFullName(user.full_name);
    return user.role;
  };

  const logout = () => {
    setRole(null);
    setAdminRole(null);
    setFullName(null);
    apiLogout().catch(() => {});
  };

  return (
    <AuthContext.Provider value={{ role, adminRole, fullName, ready, login, logout, refreshMe }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
