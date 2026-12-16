/**
 * App router — role-based routes with auth guards.
 * Screen numbering per Stitch Changes v2 (W-01..W-34).
 */

import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";
import { RequireAuth, RequireRole } from "./lib/guards";
import { getStoredUser, homeForRole } from "./lib/auth";
import { AppShell } from "./components/AppShell";
import LoginPage from "./pages/LoginPage";
import ResetPasswordPage from "./pages/ResetPasswordPage";
import SessionExpiredPage from "./pages/SessionExpiredPage";
import DeniedPage from "./pages/DeniedPage";
import NotFoundPage from "./pages/NotFoundPage";
import LandingPage from "./pages/LandingPage";
import RegisterPage from "./pages/RegisterPage";
import OnboardingPage from "./pages/OnboardingPage";
import ManagerDashboardPage from "./pages/ManagerDashboardPage";
import AdminDashboardPage from "./pages/admin/AdminDashboardPage";
import CampaignResultsPage from "./pages/admin/CampaignResultsPage";
import TemplatesModulesPage from "./pages/shared/TemplatesModulesPage";
import MyDashboardPage from "./pages/shared/MyDashboardPage";
import UrlScannerPage from "./pages/shared/UrlScannerPage";
import TwinPage from "./pages/shared/TwinPage";
import JourneyPage from "./pages/shared/JourneyPage";
import LearningPage from "./pages/shared/LearningPage";
import LessonPlayerPage from "./pages/shared/LessonPlayerPage";
import ScenariosPage from "./pages/shared/ScenariosPage";
import ScenarioPlayerPage from "./pages/shared/ScenarioPlayerPage";
import AssessmentsPage from "./pages/shared/AssessmentsPage";
import AssessmentPlayerPage from "./pages/shared/AssessmentPlayerPage";
import OrgVisibilityPage from "./pages/shared/OrgVisibilityPage";
import TwinDimensionPage from "./pages/shared/TwinDimensionPage";
import LearningPathsPage from "./pages/shared/LearningPathsPage";
import LearningPathDetailPage from "./pages/shared/LearningPathDetailPage";
import PersonalSettingsPage from "./pages/shared/SettingsPage";
import PlatformConsolePage from "./pages/shared/PlatformConsolePage";
import PlatformAdminPage from "./pages/shared/PlatformAdminPage";
import StudyPage from "./pages/shared/StudyPage";
import OrganisationsPage from "./pages/shared/OrganisationsPage";
import AssistantPage from "./pages/shared/AssistantPage";
import NotificationsPage from "./pages/shared/NotificationsPage";
import IncidentPage from "./pages/shared/IncidentPage";
import ToolkitPage from "./pages/shared/ToolkitPage";
import GamificationPage from "./pages/shared/GamificationPage";
import VerifyCertificatePage from "./pages/VerifyCertificatePage";
import VerifyEmailPage from "./pages/VerifyEmailPage";
import AcceptInvitationPage from "./pages/AcceptInvitationPage";
import ReportsPage from "./pages/shared/ReportsPage";
import SettingsPage from "./pages/admin/SettingsPage";
import AuditLogsPage from "./pages/admin/AuditLogsPage";
import RiskPolicyPage from "./pages/admin/RiskPolicyPage";
import RiskAnalyticsPage from "./pages/admin/RiskAnalyticsPage";
import OrgCulturePage from "./pages/admin/OrgCulturePage";
import CampaignPolicyPage from "./pages/admin/CampaignPolicyPage";
import CampaignsPage from "./pages/admin/CampaignsPage";
import CreateCampaignPage from "./pages/admin/CreateCampaignPage";
import EmployeesPage from "./pages/admin/EmployeesPage";
import ImportCsvPage from "./pages/admin/ImportCsvPage";

function RootRedirect() {
  const user = getStoredUser();
  if (user) {
    return <Navigate to={homeForRole(user.role)} replace />;
  }
  // N15: unauthenticated visitors land on the public landing page (W-35).
  return <LandingPage />;
}

/** Wrap page content in the AppShell sidebar layout. */
function WithShell({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}

const router = createBrowserRouter([
  { path: "/login", element: <LoginPage /> },
  { path: "/register", element: <RegisterPage /> },
  { path: "/reset-password", element: <ResetPasswordPage /> },
  { path: "/session-expired", element: <SessionExpiredPage /> },
  { path: "/denied", element: <DeniedPage /> },
  // PUBLIC certificate verification (no auth) — N10 Part 5.5.
  { path: "/verify/:code", element: <VerifyCertificatePage /> },
  { path: "/verify-email", element: <VerifyEmailPage /> },
  { path: "/accept-invitation", element: <AcceptInvitationPage /> },
  { path: "/product", element: <LandingPage /> },
  { path: "/", element: <RootRedirect /> },

  // Authenticated routes
  {
    element: <RequireAuth />,
    children: [
      // Onboarding (W-40) — accessible to every authenticated role.
      { path: "/onboarding", element: <WithShell><OnboardingPage /></WithShell> },
      // Company Admin (W-05..W-13)
      {
        element: <RequireRole roles={["company_admin", "super_admin"]} />,
        children: [
          { path: "/admin/dashboard", element: <WithShell><AdminDashboardPage /></WithShell> },
          { path: "/admin/campaigns", element: <WithShell><CampaignsPage /></WithShell> },
          { path: "/admin/campaigns/new", element: <WithShell><CreateCampaignPage /></WithShell> },
          { path: "/admin/campaigns/:campaignId", element: <WithShell><CampaignResultsPage /></WithShell> },
          { path: "/admin/employees", element: <WithShell><EmployeesPage /></WithShell> },
          { path: "/admin/employees/import", element: <WithShell><ImportCsvPage /></WithShell> },
          { path: "/admin/settings", element: <WithShell><SettingsPage /></WithShell> },
          { path: "/admin/audit", element: <WithShell><AuditLogsPage /></WithShell> },
          { path: "/admin/risk-policy", element: <WithShell><RiskPolicyPage /></WithShell> },
          { path: "/admin/risk-analytics", element: <WithShell><RiskAnalyticsPage /></WithShell> },
          { path: "/admin/org-culture", element: <WithShell><OrgCulturePage /></WithShell> },
          { path: "/admin/campaign-policy", element: <WithShell><CampaignPolicyPage /></WithShell> },
          { path: "/admin/reports", element: <WithShell><ReportsPage /></WithShell> },
          { path: "/admin/notifications", element: <WithShell><NotificationsPage /></WithShell> },
          { path: "/admin/templates", element: <WithShell><TemplatesModulesPage /></WithShell> },
        ],
      },
      // Department Manager (W-14..W-17)
      {
        element: <RequireRole roles={["department_manager", "company_admin", "super_admin"]} />,
        children: [
          { path: "/department/dashboard", element: <WithShell><ManagerDashboardPage /></WithShell> },
          { path: "/department/campaigns", element: <WithShell><CampaignsPage /></WithShell> },
          { path: "/department/campaigns/:campaignId", element: <WithShell><CampaignResultsPage /></WithShell> },
          { path: "/department/notifications", element: <WithShell><NotificationsPage /></WithShell> },
          { path: "/department/reports", element: <WithShell><ReportsPage /></WithShell> },
          { path: "/department/org-culture", element: <WithShell><OrgCulturePage /></WithShell> },
        ],
      },
      // Team Manager (W-18..W-22)
      {
        element: <RequireRole roles={["team_manager", "department_manager", "company_admin", "super_admin"]} />,
        children: [
          { path: "/team/dashboard", element: <WithShell><ManagerDashboardPage /></WithShell> },
          { path: "/team/campaigns", element: <WithShell><CampaignsPage /></WithShell> },
          { path: "/team/campaigns/:campaignId", element: <WithShell><CampaignResultsPage /></WithShell> },
          { path: "/team/notifications", element: <WithShell><NotificationsPage /></WithShell> },
          { path: "/team/org-culture", element: <WithShell><OrgCulturePage /></WithShell> },
        ],
      },
      // Employee (W-23..W-28)
      {
        element: (
          <RequireRole
            roles={[
              "employee",
              "team_manager",
              "department_manager",
              "company_admin",
              "super_admin",
            ]}
          />
        ),
        children: [
          { path: "/my/dashboard", element: <WithShell><MyDashboardPage /></WithShell> },
          { path: "/my/twin", element: <WithShell><TwinPage /></WithShell> },
          { path: "/my/twin/:dimension", element: <WithShell><TwinDimensionPage /></WithShell> },
          { path: "/my/journey", element: <WithShell><JourneyPage /></WithShell> },
          { path: "/my/learning", element: <WithShell><LearningPage /></WithShell> },
          { path: "/my/learning/paths", element: <WithShell><LearningPathsPage /></WithShell> },
          { path: "/my/learning/paths/:slug", element: <WithShell><LearningPathDetailPage /></WithShell> },
          { path: "/my/learning/:slug", element: <WithShell><LessonPlayerPage /></WithShell> },
          { path: "/my/scenarios", element: <WithShell><ScenariosPage /></WithShell> },
          { path: "/my/scenarios/:slug", element: <WithShell><ScenarioPlayerPage /></WithShell> },
          { path: "/my/assessments", element: <WithShell><AssessmentsPage /></WithShell> },
          { path: "/my/assessments/:slug", element: <WithShell><AssessmentPlayerPage /></WithShell> },
          { path: "/my/visibility", element: <WithShell><OrgVisibilityPage /></WithShell> },
          { path: "/my/settings", element: <WithShell><PersonalSettingsPage /></WithShell> },
          { path: "/my/scanner", element: <WithShell><UrlScannerPage /></WithShell> },
          { path: "/my/assistant", element: <WithShell><AssistantPage /></WithShell> },
          { path: "/my/incidents", element: <WithShell><IncidentPage /></WithShell> },
          { path: "/my/toolkit", element: <WithShell><ToolkitPage /></WithShell> },
          { path: "/my/progress", element: <WithShell><GamificationPage /></WithShell> },
          { path: "/my/reports", element: <WithShell><ReportsPage /></WithShell> },
          { path: "/my/notifications", element: <WithShell><NotificationsPage /></WithShell> },
        ],
      },
      // Super Admin / Platform (W-20, W-21, W-22)
      {
        element: <RequireRole roles={["super_admin"]} />,
        children: [
          { path: "/platform/dashboard", element: <WithShell><PlatformConsolePage /></WithShell> },
          { path: "/platform/admin", element: <WithShell><PlatformAdminPage /></WithShell> },
          { path: "/platform/study", element: <WithShell><StudyPage /></WithShell> },
          { path: "/platform/organisations", element: <WithShell><OrganisationsPage /></WithShell> },
          { path: "/platform/templates", element: <WithShell><TemplatesModulesPage /></WithShell> },
        ],
      },
    ],
  },

  // Catch-all 404
  { path: "*", element: <NotFoundPage /> },
]);

export default function AppRouter() {
  return <RouterProvider router={router} />;
}