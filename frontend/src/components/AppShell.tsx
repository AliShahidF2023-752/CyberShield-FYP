/**
 * AppShell — Sidebar navigation layout for authenticated pages.
 *
 * Stitch design system: fixed left sidebar (w-64), canvas background,
 * navy active states, Material Symbols icons.
 */
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { getStoredUser, logout, type UserRole } from "../lib/auth";
import { ContextSwitcher } from "./ContextSwitcher";

interface NavItem {
  path: string;
  label: string;
  icon: string;
  roles: UserRole[];
}

const NAV_ITEMS: NavItem[] = [
  // Admin
  { path: "/admin/dashboard", label: "Dashboard", icon: "dashboard", roles: ["company_admin"] },
  { path: "/admin/campaigns", label: "Campaigns", icon: "campaign", roles: ["company_admin"] },
  { path: "/admin/employees", label: "People & credentials", icon: "people", roles: ["company_admin"] },
  { path: "/admin/risk-analytics", label: "Risk analytics", icon: "monitoring", roles: ["company_admin"] },
  { path: "/admin/org-culture", label: "Security culture", icon: "diversity_3", roles: ["company_admin"] },
  { path: "/admin/reports", label: "Reports", icon: "description", roles: ["company_admin"] },
  { path: "/admin/audit", label: "Audit log", icon: "history", roles: ["company_admin"] },
  { path: "/admin/templates", label: "Templates & modules", icon: "library_books", roles: ["company_admin"] },
  { path: "/admin/settings", label: "Settings", icon: "settings", roles: ["company_admin"] },
  // Department manager
  { path: "/department/dashboard", label: "Dashboard", icon: "dashboard", roles: ["department_manager"] },
  { path: "/department/campaigns", label: "Campaigns", icon: "campaign", roles: ["department_manager"] },
  { path: "/department/reports", label: "Reports", icon: "description", roles: ["department_manager"] },
  { path: "/department/org-culture", label: "Security culture", icon: "diversity_3", roles: ["department_manager"] },
  { path: "/department/notifications", label: "Notifications", icon: "notifications", roles: ["department_manager"] },
  // Team manager
  { path: "/team/dashboard", label: "Dashboard", icon: "dashboard", roles: ["team_manager"] },
  { path: "/team/campaigns", label: "Campaigns", icon: "campaign", roles: ["team_manager"] },
  { path: "/team/org-culture", label: "Security culture", icon: "diversity_3", roles: ["team_manager"] },
  { path: "/team/notifications", label: "Notifications", icon: "notifications", roles: ["team_manager"] },
  // Employee
  { path: "/my/dashboard", label: "My dashboard", icon: "person", roles: ["employee"] },
  { path: "/my/twin", label: "My Twin", icon: "monitoring", roles: ["employee"] },
  { path: "/my/journey", label: "Resilience journey", icon: "route", roles: ["employee"] },
  { path: "/my/learning", label: "Learning Center", icon: "school", roles: ["employee"] },
  { path: "/my/assessments", label: "Assessments", icon: "quiz", roles: ["employee"] },
  { path: "/my/scenarios", label: "Simulation Lab", icon: "science", roles: ["employee"] },
  { path: "/my/scanner", label: "URL scanner", icon: "link", roles: ["employee"] },
  { path: "/my/assistant", label: "AI assistant", icon: "smart_toy", roles: ["employee"] },
  { path: "/my/incidents", label: "Incident companion", icon: "medical_services", roles: ["employee"] },
  { path: "/my/toolkit", label: "Defense toolkit", icon: "handyman", roles: ["employee"] },
  { path: "/my/progress", label: "My progress", icon: "emoji_events", roles: ["employee"] },
  { path: "/my/reports", label: "My reports", icon: "description", roles: ["employee"] },
  { path: "/my/visibility", label: "What my org can see", icon: "visibility", roles: ["employee"] },
  { path: "/my/settings", label: "Settings", icon: "settings", roles: ["employee"] },
  { path: "/my/notifications", label: "Notifications", icon: "notifications", roles: ["employee"] },
  // Super admin
  { path: "/platform/dashboard", label: "Platform", icon: "business", roles: ["super_admin"] },
  { path: "/platform/admin", label: "Platform admin", icon: "admin_panel_settings", roles: ["super_admin"] },
  { path: "/platform/study", label: "Study mode", icon: "science", roles: ["super_admin"] },
  { path: "/platform/organisations", label: "Organisations", icon: "apartment", roles: ["super_admin"] },
  { path: "/platform/templates", label: "Templates & modules", icon: "library_books", roles: ["super_admin"] },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const user = getStoredUser();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  // Close mobile drawer on route navigation.
  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  if (!user) return null;

  const visibleItems = NAV_ITEMS.filter((item) => item.roles.includes(user.role));

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const sidebarContent = (
    <>
      <div className="flex h-16 shrink-0 items-center justify-between border-b border-border px-6">
        <Link to="/" className="flex items-center gap-2">
          <span className="material-symbols-outlined text-navy">shield</span>
          <span className="text-lg font-semibold text-navy">CyberShield</span>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded p-1 text-on-surface-variant hover:bg-canvas lg:hidden"
          aria-label="Close navigation menu"
        >
          <span className="material-symbols-outlined text-[20px]">close</span>
        </button>
      </div>

      {/* Spec 1.2a: a persistent primary action "Check something suspicious" so
          the journey is never reachable only from the sidebar list. Shown for
          personal users (employees), pinned above the nav. */}
      {user.role === "employee" && (
        <div className="shrink-0 border-b border-border p-4">
          <Link
            to="/my/journey"
            className="flex w-full items-center justify-center gap-2 rounded-card bg-navy px-4 py-2.5 text-sm font-medium text-white transition-opacity hover:opacity-90"
          >
            <span className="material-symbols-outlined text-[18px]">troubleshoot</span>
            Check something suspicious
          </Link>
        </div>
      )}

      <nav className="flex flex-1 flex-col gap-1 overflow-y-auto p-4" aria-label="Main navigation">
        {visibleItems.map((item) => {
          const isActive =
            location.pathname === item.path ||
            (item.path !== "/" && location.pathname.startsWith(`${item.path}/`));
          return (
            <Link
              key={item.path}
              to={item.path}
              className={`flex items-center gap-3 rounded-card px-4 py-2.5 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-primary-container text-on-primary-container"
                  : "text-on-surface-variant hover:bg-canvas hover:text-navy"
              }`}
            >
              <span className="material-symbols-outlined text-[20px]">{item.icon}</span>
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="shrink-0 border-t border-border p-4">
        <ContextSwitcher />
        <div className="mb-3 flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-primary-container">
            <span className="material-symbols-outlined text-[18px] text-on-primary-container">
              person
            </span>
          </div>
          <div className="flex-1 truncate">
            <p className="truncate text-sm font-medium text-navy">{user.name}</p>
            <p className="truncate text-xs text-on-surface-variant">
              {user.role.replace(/_/g, " ")}
            </p>
          </div>
        </div>
        <button
          onClick={handleLogout}
          className="flex w-full items-center gap-2 rounded-card px-4 py-2 text-sm text-on-surface-variant hover:bg-canvas hover:text-error"
        >
          <span className="material-symbols-outlined text-[18px]">logout</span>
          Sign out
        </button>
      </div>
    </>
  );

  return (
    <div className="flex min-h-screen flex-col bg-canvas lg:flex-row">
      {/* Mobile top bar (< lg) */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-surface px-4 lg:hidden">
        <button
          type="button"
          onClick={() => setMobileOpen(true)}
          className="inline-flex items-center gap-2 rounded-card px-2 py-1.5 text-sm font-medium text-navy hover:bg-canvas"
          aria-label="Open navigation menu"
        >
          <span className="material-symbols-outlined text-[22px]">menu</span>
          <span>CyberShield</span>
        </button>
        {user.role === "employee" && (
          <Link
            to="/my/journey"
            className="rounded-card bg-navy px-3 py-1.5 text-xs font-medium text-white"
          >
            Check suspicious
          </Link>
        )}
      </header>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true">
          <div
            className="fixed inset-0 bg-black/40"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-64 flex-col border-r border-border bg-surface">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Desktop fixed sidebar */}
      <aside className="fixed left-0 top-0 z-40 hidden h-screen w-64 flex-col border-r border-border bg-surface lg:flex">
        {sidebarContent}
      </aside>

      {/* Main content */}
      <main className="flex-1 p-4 sm:p-6 lg:ml-64 lg:p-8">{children}</main>
    </div>
  );
}