/**
 * M5 frontend tests — auth helpers, guards, login page.
 */

import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { homeForRole, getStoredUser, isAuthenticated, type User } from "../lib/auth";
import LoginPage from "../pages/LoginPage";
import DeniedPage from "../pages/DeniedPage";
import { RequireRole } from "../lib/guards";

describe("auth helpers", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("maps each role to its dashboard home", () => {
    expect(homeForRole("company_admin")).toBe("/admin/dashboard");
    expect(homeForRole("department_manager")).toBe("/department/dashboard");
    expect(homeForRole("team_manager")).toBe("/team/dashboard");
    expect(homeForRole("employee")).toBe("/my/dashboard");
    expect(homeForRole("super_admin")).toBe("/platform/dashboard");
  });

  it("reads stored user from localStorage", () => {
    const user: User = {
      id: "u1",
      email: "a@b.c",
      name: "Test",
      role: "employee",
      company_id: "c1",
    };
    localStorage.setItem("user", JSON.stringify(user));

    const stored = getStoredUser();
    expect(stored).toEqual(user);
  });

  it("returns null when no user stored", () => {
    expect(getStoredUser()).toBeNull();
  });

  it("does not treat an empty access token as authenticated", () => {
    localStorage.setItem("access_token", "");
    expect(isAuthenticated()).toBe(false);
  });
});

describe("LoginPage", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("renders email and password fields", () => {
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    );

    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /sign in/i })).toBeInTheDocument();
  });

  it("shows local-AI-only reassurance text", () => {
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    );

    expect(screen.getByText(/local ai only/i)).toBeInTheDocument();
  });
});

describe("DeniedPage", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("shows access denied message", () => {
    render(
      <MemoryRouter>
        <DeniedPage />
      </MemoryRouter>
    );

    expect(screen.getByText(/access denied/i)).toBeInTheDocument();
  });

  it("links back to role dashboard when user is stored", () => {
    const user: User = {
      id: "u1",
      email: "a@b.c",
      name: "Test",
      role: "employee",
      company_id: "c1",
    };
    localStorage.setItem("user", JSON.stringify(user));

    render(
      <MemoryRouter>
        <DeniedPage />
      </MemoryRouter>
    );

    const link = screen.getByRole("link", { name: /go to your dashboard/i });
    expect(link).toHaveAttribute("href", "/my/dashboard");
  });
});

describe("RequireRole guard", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("renders children when role matches", () => {
    const user: User = {
      id: "u1",
      email: "a@b.c",
      name: "Test",
      role: "employee",
      company_id: "c1",
    };
    localStorage.setItem("user", JSON.stringify(user));

    render(
      <MemoryRouter>
        <RequireRole roles={["employee"]}>
          <div data-testid="child">OK</div>
        </RequireRole>
      </MemoryRouter>
    );

    expect(screen.getByTestId("child")).toBeInTheDocument();
  });

  it("redirects away when role does not match", () => {
    const user: User = {
      id: "u1",
      email: "a@b.c",
      name: "Test",
      role: "employee",
      company_id: "c1",
    };
    localStorage.setItem("user", JSON.stringify(user));

    render(
      <MemoryRouter initialEntries={["/admin/dashboard"]}>
        <RequireRole roles={["company_admin"]}>
          <div data-testid="child">OK</div>
        </RequireRole>
      </MemoryRouter>
    );

    // The child should NOT be rendered (guard redirects)
    expect(screen.queryByTestId("child")).not.toBeInTheDocument();
  });
});
