/**
 * W-08: Campaign results — response funnel + per-employee outcomes.
 *
 * Funnel: delivered → opened → clicked → submitted → reported.
 * Backend: GET /campaigns/{campaign_id}/results
 */

import { useState, useEffect } from "react";
import { useParams, Link } from "react-router-dom";
import api from "../../lib/api";

interface CampaignResults {
  campaign_id: string;
  campaign_name: string;
  status: string;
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
  const [data, setData] = useState<CampaignResults | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!campaignId) return;
    void (async () => {
      try {
        const response = await api.get<CampaignResults>(
          `/campaigns/${campaignId}/results`
        );
        setData(response.data);
      } catch {
        setError("Could not load campaign results.");
      }
    })();
  }, [campaignId]);

  if (error) {
    return (
      <div className="p-8">
        <p className="text-sm text-red-600">{error}</p>
        <Link to="/admin/campaigns" className="text-sm text-navy hover:underline mt-2 inline-block">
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

  const funnel = [
    { label: "Delivered", count: data.total_targets, pct: 100 },
    {
      label: "Opened",
      count: data.opened,
      pct: data.total_targets > 0 ? Math.round((data.opened / data.total_targets) * 100) : 0,
    },
    {
      label: "Clicked",
      count: data.clicked,
      pct: data.total_targets > 0 ? Math.round((data.clicked / data.total_targets) * 100) : 0,
    },
    {
      label: "Submitted",
      count: data.credential_submitted,
      pct:
        data.total_targets > 0
          ? Math.round((data.credential_submitted / data.total_targets) * 100)
          : 0,
    },
    {
      label: "Reported",
      count: data.reported,
      pct: data.total_targets > 0 ? Math.round((data.reported / data.total_targets) * 100) : 0,
    },
  ];

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-navy">{data.campaign_name}</h1>
            <span className="px-2.5 py-1 rounded-full text-xs font-medium bg-blue-100 text-blue-800">
              {STATUS_LABELS[data.status] ?? data.status}
            </span>
          </div>
          <p className="text-sm text-on-surface-variant mt-1">
            {data.total_targets} targets
          </p>
        </div>
        <Link
          to="/admin/campaigns"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-card border border-border text-sm font-medium text-on-surface-variant hover:bg-canvas transition-colors"
        >
          <span className="material-symbols-outlined text-[18px]">arrow_back</span>
          Back to campaigns
        </Link>
      </div>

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