/**
 * RBAC route guards — RequireAuth + RequireRole wrappers.
 */

import { Navigate, Outlet, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { getAccessToken, getStoredUser, type UserRole } from "../lib/auth";

/** Redirect to /login if not authenticated; preserve intended destination. */
export function RequireAuth() {
  const location = useLocation();

  if (!getAccessToken()) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  return <Outlet />;
}

/** Require a specific role (or any of several). Deny → /denied page. */
export function RequireRole({ roles, children }: { roles: UserRole[]; children?: ReactNode }) {
  const user = getStoredUser();

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (!roles.includes(user.role)) {
    return <Navigate to="/denied" replace />;
  }

  return children ? <>{children}</> : <Outlet />;
}