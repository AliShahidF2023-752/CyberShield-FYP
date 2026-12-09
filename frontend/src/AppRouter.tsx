/**
 * App router — role-based routes with auth guards.
 * Screen numbering per Stitch Changes v2 (W-01..W-34).
 */

import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";
import { RequireAuth, RequireRole } from "./lib/guards";
import { getStoredUser, homeForRole } from "./lib/auth";
import LoginPage from "./pages/LoginPage";
import DeniedPage from "./pages/DeniedPage";
import DashboardPlaceholder from "./pages/DashboardPlaceholder";
import AssistantPage from "./pages/shared/AssistantPage";

function RootRedirect() {
  const user = getStoredUser();
  if (user) {
    return <Navigate to={homeForRole(user.role)} replace />;
  }
  return <Navigate to="/login" replace />;
}

const router = createBrowserRouter([
  { path: "/login", element: <LoginPage /> },
  { path: "/denied", element: <DeniedPage /> },
  { path: "/", element: <RootRedirect /> },

  // Authenticated routes
  {
    element: <RequireAuth />,
    children: [
      // Company Admin (W-08..W-13)
      {
        element: <RequireRole roles={["company_admin", "super_admin"]} />,
        children: [
          { path: "/admin/dashboard", element: <DashboardPlaceholder title="Organisation Dashboard" /> },
        ],
      },
      // Department Manager (W-14..W-17)
      {
        element: <RequireRole roles={["department_manager", "company_admin", "super_admin"]} />,
        children: [
          { path: "/department/dashboard", element: <DashboardPlaceholder title="Department Dashboard" /> },
        ],
      },
      // Team Manager (W-18..W-22)
      {
        element: <RequireRole roles={["team_manager", "department_manager", "company_admin", "super_admin"]} />,
        children: [
          { path: "/team/dashboard", element: <DashboardPlaceholder title="Team Dashboard" /> },
        ],
      },
      // Employee (W-23..W-28)
      {
        element: <RequireRole roles={["employee", "company_admin", "super_admin"]} />,
        children: [
          { path: "/my/dashboard", element: <DashboardPlaceholder title="My Awareness" /> },
          { path: "/my/assistant", element: <AssistantPage /> },
        ],
      },
      // Super Admin / Platform (W-29..W-34)
      {
        element: <RequireRole roles={["super_admin"]} />,
        children: [
          { path: "/platform/dashboard", element: <DashboardPlaceholder title="Platform Health" /> },
        ],
      },
    ],
  },
]);

export default function AppRouter() {
  return <RouterProvider router={router} />;
}