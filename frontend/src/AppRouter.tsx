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
import MyDashboardPage from "./pages/shared/MyDashboardPage";
import UrlScannerPage from "./pages/shared/UrlScannerPage";
import PlatformConsolePage from "./pages/shared/PlatformConsolePage";
import AssistantPage from "./pages/shared/AssistantPage";
import NotificationsPage from "./pages/shared/NotificationsPage";
import ReportsPage from "./pages/shared/ReportsPage";
import SettingsPage from "./pages/admin/SettingsPage";
import AuditLogsPage from "./pages/admin/AuditLogsPage";
import RiskPolicyPage from "./pages/admin/RiskPolicyPage";
import RiskAnalyticsPage from "./pages/admin/RiskAnalyticsPage";
import CampaignPolicyPage from "./pages/admin/CampaignPolicyPage";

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
          { path: "/admin/settings", element: <SettingsPage /> },
          { path: "/admin/audit", element: <AuditLogsPage /> },
          { path: "/admin/risk-policy", element: <RiskPolicyPage /> },
          { path: "/admin/risk-analytics", element: <RiskAnalyticsPage /> },
          { path: "/admin/campaign-policy", element: <CampaignPolicyPage /> },
          { path: "/admin/reports", element: <ReportsPage /> },
          { path: "/admin/notifications", element: <NotificationsPage /> },
        ],
      },
      // Department Manager (W-14..W-17)
      {
        element: <RequireRole roles={["department_manager", "company_admin", "super_admin"]} />,
        children: [
          { path: "/department/dashboard", element: <DashboardPlaceholder title="Department Dashboard" /> },
          { path: "/department/notifications", element: <NotificationsPage /> },
          { path: "/department/reports", element: <ReportsPage /> },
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
          { path: "/my/dashboard", element: <MyDashboardPage /> },
          { path: "/my/scanner", element: <UrlScannerPage /> },
          { path: "/my/assistant", element: <AssistantPage /> },
          { path: "/my/notifications", element: <NotificationsPage /> },
        ],
      },
      // Super Admin / Platform (W-29..W-34)
      {
        element: <RequireRole roles={["super_admin"]} />,
        children: [
          { path: "/platform/dashboard", element: <PlatformConsolePage /> },
        ],
      },
    ],
  },
]);

export default function AppRouter() {
  return <RouterProvider router={router} />;
}