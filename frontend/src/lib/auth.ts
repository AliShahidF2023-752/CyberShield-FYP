/**
 * Auth helpers — login, logout, session state, role redirect map.
 */

import api from "./api";

export type UserRole =
  | "company_admin"
  | "department_manager"
  | "team_manager"
  | "employee"
  | "super_admin";

export interface User {
  id: string;
  email: string;
  name: string;
  role: UserRole;
  company_id: string;
}

export interface LoginResult {
  access_token: string;
  token_type: string;
  redirect: string;
  user: User;
}

/** Role → dashboard home path (mirrors backend ROLE_HOME_MAP). */
export const ROLE_HOME: Record<UserRole, string> = {
  company_admin: "/admin/dashboard",
  department_manager: "/department/dashboard",
  team_manager: "/team/dashboard",
  employee: "/my/dashboard",
  super_admin: "/platform/dashboard",
};

export async function login(email: string, password: string): Promise<LoginResult> {
  const response = await api.post<LoginResult>("/auth/login", { email, password });
  const result = response.data;
  localStorage.setItem("access_token", result.access_token);
  localStorage.setItem("user", JSON.stringify(result.user));
  return result;
}

export async function logout(): Promise<void> {
  try {
    await api.post("/auth/logout");
  } finally {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user");
  }
}

export function getStoredUser(): User | null {
  const raw = localStorage.getItem("user");
  if (!raw) return null;
  try {
    return JSON.parse(raw) as User;
  } catch {
    return null;
  }
}

export function getAccessToken(): string | null {
  return localStorage.getItem("access_token");
}

export function isAuthenticated(): boolean {
  return getAccessToken() !== null;
}

/** Where should this role land after login? */
export function homeForRole(role: UserRole): string {
  return ROLE_HOME[role] ?? "/";
}