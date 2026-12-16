/**
 * Presentation regression tests for the risk analytics / manager dashboard
 * readiness labels (spec 1.4).
 *
 * - Tier distribution labels must use readiness wording
 *   (critical→Needs focus, high_risk→Building, at_risk→Developing,
 *   developing→Strong, aware→Resilient).
 * - Flagged employee counts must be labelled "Flagged", not "Needs focus".
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import api from "../lib/api";
import RiskAnalyticsPage from "../pages/admin/RiskAnalyticsPage";
import ManagerDashboardPage from "../pages/ManagerDashboardPage";

vi.mock("../lib/api", () => {
  const get = vi.fn();
  return {
    default: { get, post: vi.fn() },
    api: { get, post: vi.fn() },
    apiErrorMessage: (_e: unknown, fallback: string) => fallback,
  };
});

const mockedGet = vi.mocked(api.get);

const riskAnalyticsData = {
  total_employees: 10,
  flagged_employees: 2,
  average_score: 62.5,
  tier_distribution: [
    { tier: "critical", count: 3 },
    { tier: "high_risk", count: 2 },
    { tier: "at_risk", count: 1 },
    { tier: "developing", count: 1 },
    { tier: "aware", count: 3 },
  ],
  dimension_averages: [],
  recent_trend: [],
};

const scopedOverviewData = {
  scope: "department",
  scope_name: "Engineering",
  total_employees: 10,
  employees_tested: 5,
  flagged_employees: 1,
  average_score: 62.5,
  click_rate: 20,
  credential_submission_rate: 10,
  reporting_rate: 5,
  pending_approvals: 0,
};

function stubRiskAnalyticsApi() {
  mockedGet.mockImplementation((url: string) => {
    if (url === "/risk/analytics") {
      return Promise.resolve({ data: riskAnalyticsData } as never);
    }
    return Promise.resolve({ data: null } as never);
  });
}

function stubManagerDashboardApi() {
  mockedGet.mockImplementation((url: string) => {
    if (url === "/dashboard/overview-scoped") {
      return Promise.resolve({ data: scopedOverviewData } as never);
    }
    return Promise.resolve({ data: null } as never);
  });
}

describe("risk analytics and manager dashboard presentation labels", () => {
  beforeEach(() => {
    localStorage.clear();
    mockedGet.mockReset();
  });

  afterEach(() => {
    cleanup();
    localStorage.clear();
  });

  it("RiskAnalyticsPage labels tiers with readiness wording", async () => {
    stubRiskAnalyticsApi();

    render(<RiskAnalyticsPage />);

    expect(await screen.findByText(/Needs focus/)).toBeInTheDocument();
    expect(screen.getByText(/Building/)).toBeInTheDocument();
    expect(screen.getByText(/Developing/)).toBeInTheDocument();
    expect(screen.getByText(/Strong/)).toBeInTheDocument();
    expect(screen.getByText(/Resilient/)).toBeInTheDocument();

    expect(screen.queryByText(/Critical/)).toBeNull();
    expect(screen.queryByText(/High Risk/)).toBeNull();
    expect(screen.queryByText(/At Risk/)).toBeNull();
  });

  it("RiskAnalyticsPage labels the flagged count as Flagged", async () => {
    stubRiskAnalyticsApi();

    render(<RiskAnalyticsPage />);

    expect(await screen.findByText("Flagged")).toBeInTheDocument();
    expect(
      screen.getByText("Score below 55 with 2+ clicks")
    ).toBeInTheDocument();
  });

  it("ManagerDashboardPage labels the flagged count as Flagged", async () => {
    stubManagerDashboardApi();

    render(
      <MemoryRouter>
        <ManagerDashboardPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("Flagged")).toBeInTheDocument();
    expect(screen.queryByText("Needs focus")).toBeNull();
  });
});
