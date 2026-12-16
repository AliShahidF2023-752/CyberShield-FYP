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
  company_id: string | null;
  ctx?: "personal" | "org";
}

export interface LoginResult {
  access_token: string;
  token_type: string;
  redirect: string;
  user: User;
  /** N-9: True when the password was correct but the account has MFA on —
   *  no token is issued yet; the client must collect a code and POST
   *  /auth/mfa-challenge to complete the login. */
  mfa_required?: boolean;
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
  // N-9: when MFA is required the backend returns no token; do NOT store an
  // empty token (that would look authenticated). The caller handles the
  // challenge step instead.
  if (!result.mfa_required) {
    localStorage.setItem("access_token", result.access_token);
    localStorage.setItem("user", JSON.stringify(result.user));
  }
  return result;
}

/** Complete an MFA-enabled login with a TOTP or recovery code (N-9). */
export async function mfaChallenge(
  email: string,
  password: string,
  token: string
): Promise<LoginResult> {
  const response = await api.post<LoginResult>("/auth/mfa-challenge", {
    email,
    password,
    token,
  });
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
  return Boolean(getAccessToken());
}

/** One of the caller's active organisation memberships (N15 context switcher). */
export interface Membership {
  membership_id: string;
  company_id: string;
  company_name: string;
  role: string;
}

/**
 * List the caller's active organisation memberships (N15). Used by the context
 * switcher. Returns [] for personal-only users and on any error (the switcher
 * simply shows nothing to switch).
 */
export async function getMemberships(): Promise<Membership[]> {
  try {
    const response = await api.get<Membership[]>("/identity/memberships");
    return response.data;
  } catch {
    return [];
  }
}

/**
 * Switch the active context to an organisation or personal workspace (N15).
 * Pass `companyId = null` to switch to the Personal workspace.
 */
export async function switchContext(
  email: string,
  password: string,
  companyId: string | null
): Promise<LoginResult> {
  const response = await api.post<LoginResult>("/identity/switch-context", {
    email,
    password,
    company_id: companyId,
  });
  const result = response.data;
  localStorage.setItem("access_token", result.access_token);
  localStorage.setItem("user", JSON.stringify({ ...result.user, ctx: companyId ? "org" : "personal" }));
  return result;
}

export async function switchToOrganisation(
  email: string,
  password: string,
  companyId: string
): Promise<LoginResult> {
  return switchContext(email, password, companyId);
}

/** Where should this role land after login? */
export function homeForRole(role: UserRole): string {
  return ROLE_HOME[role] ?? "/";
}

/**
 * Route-prefix → allowed roles (mirrors AppRouter guards).
 * Used to decide whether a preserved "intended destination" may be honored
 * after login; anything unmatched falls back to the role home.
 */
const ROUTE_ROLES: Array<[prefix: string, roles: UserRole[]]> = [
  ["/platform/", ["super_admin"]],
  ["/admin/", ["company_admin", "super_admin"]],
  ["/department/", ["department_manager", "company_admin", "super_admin"]],
  ["/team/", ["team_manager", "company_admin", "department_manager", "super_admin"]],
  ["/my/", ["employee", "company_admin", "department_manager", "team_manager", "super_admin"]],
];

/** Can `role` access the route at `path`? Unmatched paths are allowed. */
export function roleAllows(path: string, role: UserRole): boolean {
  for (const [prefix, roles] of ROUTE_ROLES) {
    if (path.startsWith(prefix)) return roles.includes(role);
  }
  return true;
}
