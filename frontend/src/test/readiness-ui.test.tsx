/**
 * Presentation regression tests for the readiness-language audit fixes:
 * - /my/dashboard shows one readiness index (no second legacy "My Awareness" score)
 * - /my/twin Strengths and Needs focus are disjoint and confidence-aware
 * - /admin/risk-policy renders spec readiness bands without duplicate React keys
 * - /admin/templates shows a loading state instead of flashing "No templates found"
 */

import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import api from "../lib/api";
import MyDashboardPage from "../pages/shared/MyDashboardPage";
import TwinPage from "../pages/shared/TwinPage";
import RiskPolicyPage from "../pages/admin/RiskPolicyPage";
import TemplatesModulesPage from "../pages/shared/TemplatesModulesPage";

vi.mock("../lib/api", () => {
  const get = vi.fn();
  return {
    default: { get, post: vi.fn() },
    api: { get, post: vi.fn() },
    apiErrorMessage: (_e: unknown, fallback: string) => fallback,
  };
});

const mockedGet = vi.mocked(api.get);

function stubDashboardApi() {
  mockedGet.mockImplementation((url: string) => {
    switch (url) {
      case "/twin":
        return Promise.resolve({
          data: {
            overall_index: 55,
            assessed_dimensions: 5,
            total_dimensions: 13,
            dimensions: [],
          },
        }) as never;
      case "/twin/recommendations":
        return Promise.resolve({
          data: [
            {
              title: "Take the short topic assessment",
              reason: "Password security has not been assessed yet.",
              href: "/my/assessments",
            },
          ],
        }) as never;
      case "/me/summary":
        return Promise.resolve({
          data: {
            name: "Employee 1",
            email: "employee1@acme.example",
            department: "Engineering",
            score: 35,
            tier: "critical",
            confidence: "medium",
            flagged: true,
            flag_reason: "Low overall score — repeated risky interactions",
            campaigns_participated: 4,
            risky_clicks: 3,
            credential_submissions: 0,
            threats_reported: 1,
            safe_decisions: 2,
            training_completed: 3,
            quiz_average: null,
            last_calculated_at: null,
            reasons: [
              { dimension: "link", effect: "negative", detail: "3 simulation link click(s) recorded" },
            ],
          },
        }) as never;
      case "/me/history":
        return Promise.resolve({ data: [] }) as never;
      case "/me/training":
        return Promise.resolve({ data: [] }) as never;
      case "/me/consent":
        return Promise.resolve({
          data: {
            consent_status: "granted",
            consent_recorded_at: null,
            policy_version: "v1",
            show_notice: false,
          },
        }) as never;
      default:
        return Promise.resolve({ data: null }) as never;
    }
  });
}

function twinProfile(perDimension: Array<Record<string, unknown>>) {
  return {
    overall_index: 55,
    assessed_dimensions: perDimension.filter((d) => d.status === "assessed").length,
    total_dimensions: 13,
    evidence_count: 9,
    calc_version: "twin-v1",
    disclaimer:
      "Illustrative readiness index based on your training and practice. It is not a verified security rating.",
    per_dimension: perDimension,
  };
}

function dim(
  dimension: string,
  score: number | null,
  confidence = "low",
  status = "assessed"
) {
  return {
    dimension,
    score,
    confidence,
    trend: null,
    evidence_count: 1,
    kinds_observed: [],
    kinds_missing: [],
    status,
    kind_scores: null,
  };
}

describe("readiness presentation fixes", () => {
  beforeEach(() => {
    localStorage.clear();
    mockedGet.mockReset();
  });

  afterEach(() => {
    cleanup();
    localStorage.clear();
  });

  it("MyDashboardPage shows a single readiness score without legacy flag language", async () => {
    localStorage.setItem(
      "user",
      JSON.stringify({
        id: "u1",
        email: "employee1@acme.example",
        name: "Employee 1",
        role: "employee",
        company_id: "c1",
      })
    );
    stubDashboardApi();

    render(
      <MemoryRouter>
        <MyDashboardPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("My Cyber Resilience")).toBeInTheDocument();
    expect(await screen.findByText("Activity summary")).toBeInTheDocument();
    expect(screen.getByText("55")).toBeInTheDocument();
    expect(screen.getByText("Building")).toBeInTheDocument();
    expect(screen.getByText("Extra practice suggested")).toBeInTheDocument();

    expect(screen.queryByText("My Awareness")).not.toBeInTheDocument();
    expect(screen.queryByText(/Flagged for extra training/i)).not.toBeInTheDocument();
    expect(
      screen.queryByText(/Low overall score — repeated risky interactions/)
    ).not.toBeInTheDocument();
    expect(screen.queryByText("35")).not.toBeInTheDocument();
    expect(screen.getByText(/start with one of the recommended next actions/i)).toBeInTheDocument();
  });

  it("TwinPage keeps Strengths and Needs focus disjoint and separates low confidence", async () => {
    mockedGet.mockImplementation((url: string) => {
      if (url === "/twin") {
        return Promise.resolve({
          data: twinProfile([
            dim("phishing_recognition", 20),
            dim("social_engineering_awareness", 60),
            dim("browser_web_safety", 65),
            dim("financial_fraud_awareness", 60),
            dim("incident_response_preparedness", 72),
            dim("password_security", null, "low", "not_assessed"),
          ]),
        }) as never;
      }
      return Promise.resolve({ data: [] }) as never;
    });

    render(
      <MemoryRouter>
        <TwinPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("Your Cybersecurity Twin")).toBeInTheDocument();
    expect(screen.getByText("No confirmed strengths yet — keep practising to build confidence.")).toBeInTheDocument();
    expect(screen.getByText(/Building confidence \(low confidence\):/i)).toBeInTheDocument();

    // Previously listed in BOTH Strengths and Needs focus.
    expect(screen.queryByText("Social engineering — 60 (low confidence)")).not.toBeInTheDocument();
    expect(
      screen.queryByText("Incident response — 72 (low confidence)")
    ).not.toBeInTheDocument();
    // The one genuine low score stays in Needs focus.
    expect(screen.getByText("Phishing recognition — 20 (low confidence)")).toBeInTheDocument();
  });

  it("TwinPage lists a confirmed strength in Strengths only", async () => {
    mockedGet.mockImplementation((url: string) => {
      if (url === "/twin") {
        return Promise.resolve({
          data: twinProfile([
            dim("browser_web_safety", 82, "medium"),
            dim("phishing_recognition", 30, "medium"),
            dim("financial_fraud_awareness", 55, "low"),
          ]),
        }) as never;
      }
      return Promise.resolve({ data: [] }) as never;
    });

    render(
      <MemoryRouter>
        <TwinPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("Your Cybersecurity Twin")).toBeInTheDocument();
    expect(
      screen.getAllByText("Browser / web safety — 82 (medium confidence)")
    ).toHaveLength(1);
    expect(screen.getByText("Phishing recognition — 30 (medium confidence)")).toBeInTheDocument();
    expect(screen.getByText("Financial fraud — 55 (low confidence)")).toBeInTheDocument();
    expect(screen.queryByText(/Building confidence \(low confidence\):/i)).not.toBeInTheDocument();
  });

  it("RiskPolicyPage renders spec readiness bands without duplicate-key errors", async () => {
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    mockedGet.mockResolvedValue({
      data: { version: 3, risk_thresholds: { flag_threshold: 55 } },
    } as never);

    render(<RiskPolicyPage />);

    expect(await screen.findByText("Readiness tiers")).toBeInTheDocument();
    expect(screen.getByText("Resilient")).toBeInTheDocument();
    expect(screen.getByText("90–100")).toBeInTheDocument();
    expect(screen.getByText("Needs focus")).toBeInTheDocument();
    expect(screen.getAllByRole("row")).toHaveLength(5);

    const dupKeyErrors = errorSpy.mock.calls.filter((args) =>
      args.map(String).join(" ").match(/same key|two children/i)
    );
    expect(dupKeyErrors).toHaveLength(0);
    errorSpy.mockRestore();
  });

  it("TemplatesModulesPage shows loading state before rendering templates", async () => {
    let resolveRequest!: (value: unknown) => void;
    mockedGet.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveRequest = resolve;
        }) as never
    );

    render(<TemplatesModulesPage />);

    expect(screen.getByText("Loading templates…")).toBeInTheDocument();
    expect(screen.queryByText(/No templates found/)).not.toBeInTheDocument();

    resolveRequest({
      data: [
        {
          id: "t1",
          name: "Template 1: Credential Harvest",
          scenario_type: "credential_harvest",
          subject: "Action required",
          approval_status: "approved",
          difficulty: 1,
          llm_generated: false,
        },
      ],
    });

    expect(await screen.findByText("Template 1: Credential Harvest")).toBeInTheDocument();
    expect(screen.queryByText("Loading templates…")).not.toBeInTheDocument();
  });
});
