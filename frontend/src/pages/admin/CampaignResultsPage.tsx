/**
 * W-08: Campaign results — response funnel + per-employee outcomes.
 *
 * Funnel: delivered → opened → clicked → submitted → reported.
 * Backend: GET /campaigns/{campaign_id}/results
 * Also hosts the approval workflow actions (UC-16): approve / reject / launch.
 */

import { useState, useEffect, useCallback } from "react";
import { useParams, Link, useLocation } from "react-router-dom";
import api from "../../lib/api";
import { getStoredUser } from "../../lib/auth";

interface CampaignResults {
  campaign_id: string;
  campaign_name: string;
  status: string;
  approval_status: string;
  manager_id: string | null;
  department_id: string | null;
  total_targets: number;
  sent: number;
  opened: number;
  clicked: number;
  credential_submitted: number;
  reported: number;
  safe_decisions: number;
}

const STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  pending_approval: "Pending approval",
  approved: "Approved",
  active: "Running",
  completed: "Completed",
  archived: "Archived",
};

export default function CampaignResultsPage() {
  const { campaignId } = useParams<{ campaignId: string }>();
  const { pathname } = useLocation();
  // Works under /admin/campaigns/:id, /department/campaigns/:id and /team/campaigns/:id
  const base = pathname.startsWith("/department")
    ? "/department"
    : pathname.startsWith("/team")
      ? "/team"
      : "/admin";
  const [data, setData] = useState<CampaignResults | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [authorised, setAuthorised] = useState(false);
  const user = getStoredUser();
  const isCreator = !!user && !!data?.manager_id && data.manager_id === user.id;
  const canApprove =
    !!user &&
    ["department_manager", "company_admin", "super_admin"].includes(user.role) &&
    !isCreator;
  const canLaunch = !!user && ["company_admin", "super_admin"].includes(user.role);

  const load = useCallback(async () => {
    if (!campaignId) return;
    try {
      const response = await api.get<CampaignResults>(
        `/campaigns/${campaignId}/results`
      );
      setData(response.data);
    } catch {
      setError("Could not load campaign results.");
    }
  }, [campaignId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function runAction(path: string, body: Record<string, unknown>, successMsg: string) {
    setActionBusy(true);
    setActionError(null);
    setNotice(null);
    try {
      await api.post(`/campaigns/${campaignId}/${path}`, body);
      setNotice(successMsg);
      await load();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setActionError(typeof detail === "string" ? detail : "Action failed. Please try again.");
    } finally {
      setActionBusy(false);
    }
  }

  if (error) {
    return (
      <div className="p-8">
        <p className="text-sm text-red-600">{error}</p>
        <Link to={`${base}/campaigns`} className="text-sm text-navy hover:underline mt-2 inline-block">
          ← Back to campaigns
        </Link>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="p-8">
        <p className="text-sm text-on-surface-variant">Loading…</p>
      </div>
    );
  }

  // Funnel rates use delivered (sent) targets as the base — targets added to a
  // draft that has not launched yet have not been delivered.
  const sent = data.sent;
  const pctOfSent = (n: number) => (sent > 0 ? Math.round((n / sent) * 100) : 0);
  const funnel = [
    {
      label: "Delivered",
      count: sent,
      pct: data.total_targets > 0 ? Math.round((sent / data.total_targets) * 100) : 0,
    },
    { label: "Opened", count: data.opened, pct: pctOfSent(data.opened) },
    { label: "Clicked", count: data.clicked, pct: pctOfSent(data.clicked) },
    { label: "Submitted", count: data.credential_submitted, pct: pctOfSent(data.credential_submitted) },
    { label: "Reported", count: data.reported, pct: pctOfSent(data.reported) },
  ];

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-2xl font-bold text-navy">{data.campaign_name}</h1>
            <span className="px-2.5 py-1 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
              {STATUS_LABELS[data.status] ?? data.status}
            </span>
            <span
              className={`px-2.5 py-1 rounded-full text-xs font-medium ${
                data.approval_status === "approved"
                  ? "bg-green-100 text-green-800"
                  : "bg-amber-100 text-amber-800"
              }`}
            >
              {data.approval_status === "approved" ? "Approved" : "Pending approval"}
            </span>
          </div>
          <p className="text-sm text-on-surface-variant mt-1">
            {data.total_targets} targets
          </p>
        </div>
        <Link
          to={`${base}/campaigns`}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-card border border-border text-sm font-medium text-on-surface-variant hover:bg-canvas transition-colors"
        >
          <span className="material-symbols-outlined text-[18px]">arrow_back</span>
          Back to campaigns
        </Link>
      </div>

      {/* Approval workflow actions (UC-16) */}
      {user && data && (
        <section className="bg-surface border border-border rounded-card p-6 space-y-3">
          <h2 className="text-base font-semibold text-navy">Workflow actions</h2>
          {(actionError || notice) && (
            <div
              className={`p-3 text-sm rounded border ${
                actionError
                  ? "text-red-700 bg-red-50 border-red-200"
                  : "text-green-800 bg-green-50 border-green-200"
              }`}
            >
              {actionError ?? notice}
            </div>
          )}
          <div className="flex flex-wrap gap-3">
            {data.approval_status !== "approved" && data.status === "draft" && (
              <>
                {canApprove ? (
                  <>
                    <button
                      onClick={() => void runAction("approve", {}, "Campaign approved — ready for launch.")}
                      disabled={actionBusy}
                      className="px-4 py-2 rounded-card bg-navy text-white text-sm font-medium hover:bg-navy-dark disabled:opacity-50 transition-colors"
                    >
                      Approve campaign
                    </button>
                    <button
                      onClick={() => void runAction("reject", { reason: "Rejected via UI" }, "Campaign rejected — back to draft.")}
                      disabled={actionBusy}
                      className="px-4 py-2 rounded-card border border-border text-sm font-medium text-on-surface-variant hover:bg-canvas disabled:opacity-50 transition-colors"
                    >
                      Reject
                    </button>
                  </>
                ) : isCreator ? (
                  <p className="text-sm text-on-surface-variant">
                    Waiting for approval. A department manager (not the campaign creator)
                    must approve this campaign before it can be launched.
                  </p>
                ) : (
                  <p className="text-sm text-on-surface-variant">
                    Waiting for department manager approval before this campaign can launch.
                  </p>
                )}
              </>
            )}
            {data.approval_status === "approved" && data.status === "draft" && (
              canLaunch ? (
                <div className="space-y-3">
                  <label className="flex cursor-pointer items-start gap-3 rounded-card border border-tertiary-container bg-tertiary-container p-3 text-sm">
                    <input
                      type="checkbox"
                      checked={authorised}
                      onChange={(e) => setAuthorised(e.target.checked)}
                      className="mt-0.5"
                    />
                    <span className="text-on-surface-variant">
                      I authorise this launch and confirm the targeted employees have
                      recorded consent for simulated phishing emails.
                    </span>
                  </label>
                  <button
                    onClick={() =>
                      void runAction(
                        "launch",
                        { consent_confirmed: authorised, consent_policy_version: "v1" },
                        "Campaign launched — simulation emails are being delivered."
                      )
                    }
                    disabled={actionBusy || !authorised || data.total_targets === 0}
                    className="px-4 py-2 rounded-card bg-risk-low text-white text-sm font-medium hover:opacity-90 disabled:opacity-50 transition-colors"
                    title={data.total_targets === 0 ? "Add targets before launching" : undefined}
                  >
                    Launch campaign
                  </button>
                </div>
              ) : (
                <p className="text-sm text-on-surface-variant">
                  Approved. A company administrator must authorise and launch this campaign.
                </p>
              )
            )}
            {data.status === "active" && canLaunch && (
              <button
                onClick={() =>
                  void runAction("complete", {}, "Campaign marked complete.")
                }
                disabled={actionBusy}
                className="px-4 py-2 rounded-card border border-border text-sm font-medium text-on-surface-variant hover:bg-canvas disabled:opacity-50 transition-colors"
                title="Mark this campaign complete (stops further activity)"
              >
                Mark complete
              </button>
            )}
          </div>
        </section>
      )}

      {/* Response funnel */}
      <section className="bg-surface border border-border rounded-card p-6">
        <h2 className="text-base font-semibold text-navy mb-4">Response funnel</h2>
        <div className="space-y-3">
          {funnel.map((step) => (
            <div key={step.label} className="flex items-center gap-4">
              <span className="w-24 text-sm font-medium text-on-surface-variant shrink-0">
                {step.label}
              </span>
              <div className="flex-1 h-8 bg-canvas rounded-card overflow-hidden relative">
                <div
                  className="h-full bg-navy transition-all duration-300"
                  style={{ width: `${step.pct}%` }}
                />
                <span className="absolute inset-0 flex items-center px-3 text-sm font-medium text-navy">
                  {step.count}
                </span>
              </div>
              <span className="w-12 text-right text-sm tabular-nums text-on-surface-variant shrink-0">
                {step.pct}%
              </span>
            </div>
          ))}
        </div>
      </section>

      {/* Safe decisions */}
      {data.safe_decisions > 0 && (
        <section className="bg-risk-low-container border border-risk-low rounded-card p-4 flex items-start gap-3">
          <span className="material-symbols-outlined text-risk-low shrink-0" aria-hidden="true">
            check_circle
          </span>
          <div>
            <p className="text-sm font-medium text-on-surface">
              {data.safe_decisions} employee{data.safe_decisions === 1 ? "" : "s"} made the safe
              decision and reported the simulation.
            </p>
          </div>
        </section>
      )}
    </div>
  );
}