/**
 * Campaigns list page (W-06).
 *
 * Shows all campaigns with status, target count, and actions.
 */

import { useState, useEffect, useCallback } from "react";
import { Link, useLocation } from "react-router-dom";
import api from "../../lib/api";

interface Campaign {
  id: string;
  name: string;
  description: string | null;
  status: string;
  approval_status: string;
  target_count: number;
  created_at: string | null;
  launched_at: string | null;
}

const STATUS_BADGES: Record<string, { label: string; className: string }> = {
  draft: { label: "Draft", className: "bg-secondary-container text-on-surface-variant" },
  active: { label: "Active", className: "bg-risk-low-container text-risk-low" },
  completed: { label: "Completed", className: "bg-primary-container text-on-primary-container" },
  cancelled: { label: "Cancelled", className: "bg-error-container text-on-error-container" },
};

const APPROVAL_BADGES: Record<string, { label: string; className: string }> = {
  draft: { label: "Pending approval", className: "bg-tertiary-container text-tertiary" },
  approved: { label: "Approved", className: "bg-risk-low-container text-risk-low" },
  rejected: { label: "Rejected", className: "bg-error-container text-on-error-container" },
};

export default function CampaignsPage() {
  const { pathname } = useLocation();
  // Works under /admin/campaigns (company admin), /department/campaigns (dept manager)
  // and /team/campaigns (team manager)
  const base = pathname.startsWith("/department")
    ? "/department"
    : pathname.startsWith("/team")
      ? "/team"
      : "/admin";
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<string>("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = filter ? { status: filter } : {};
      const response = await api.get<Campaign[]>("/campaigns", { params });
      setCampaigns(response.data);
    } catch {
      setError("Could not load campaigns. Please try again.");
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <span className="material-symbols-outlined animate-spin text-navy">progress_activity</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-card border border-error-container bg-error-container p-4 text-on-error-container">
        {error}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-navy">Campaigns</h1>
          <p className="mt-1 text-sm text-on-surface-variant">
            Manage phishing simulation campaigns
          </p>
        </div>
        {base === "/admin" && (
          <Link
            to="/admin/campaigns/new"
            className="flex items-center gap-2 rounded-card bg-navy px-4 py-2.5 text-sm font-medium text-white hover:bg-navy-light"
          >
            <span className="material-symbols-outlined text-[20px]">add</span>
            New campaign
          </Link>
        )}
      </div>

      {/* Filter */}
      <div className="flex gap-2">
        {["", "draft", "active", "completed", "cancelled"].map((s) => (
          <button
            key={s}
            onClick={() => setFilter(s)}
            className={`rounded-card px-3 py-1.5 text-sm font-medium transition-colors ${
              filter === s
                ? "bg-primary-container text-on-primary-container"
                : "bg-surface text-on-surface-variant hover:bg-canvas"
            }`}
          >
            {s === "" ? "All" : s.charAt(0).toUpperCase() + s.slice(1)}
          </button>
        ))}
      </div>

      {/* Empty state (W-23) */}
      {campaigns.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-card border border-border bg-surface py-16">
          <span className="material-symbols-outlined text-[48px] text-outline">campaign</span>
          <h2 className="mt-4 text-lg font-medium text-navy">No campaigns yet</h2>
          <p className="mt-2 text-sm text-on-surface-variant">
            Create your first campaign to start testing security awareness
          </p>
          {base === "/admin" ? (
            <Link
              to="/admin/campaigns/new"
              className="mt-6 flex items-center gap-2 rounded-card bg-navy px-4 py-2.5 text-sm font-medium text-white hover:bg-navy-light"
            >
              <span className="material-symbols-outlined text-[20px]">add</span>
              Create campaign
            </Link>
          ) : (
            <p className="mt-4 text-sm text-on-surface-variant">
              Campaigns are created by a company administrator.
            </p>
          )}
        </div>
      ) : (
        /* Campaign table */
        <div className="overflow-hidden rounded-card border border-border bg-surface">
          <table className="w-full">
            <thead className="border-b border-border bg-canvas">
              <tr>
                <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                  Campaign
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                  Status
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                  Approval
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                  Targets
                </th>
                <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                  Created
                </th>
                <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {campaigns.map((campaign) => {
                const statusBadge = STATUS_BADGES[campaign.status] || STATUS_BADGES.draft;
                const approvalBadge = APPROVAL_BADGES[campaign.approval_status] || APPROVAL_BADGES.draft;
                return (
                  <tr key={campaign.id} className="hover:bg-canvas">
                    <td className="px-4 py-3">
                      <div className="font-medium text-navy">{campaign.name}</div>
                      {campaign.description && (
                        <div className="mt-0.5 text-sm text-on-surface-variant">
                          {campaign.description}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${statusBadge.className}`}>
                        {statusBadge.label}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${approvalBadge.className}`}>
                        {approvalBadge.label}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-sm text-on-surface">
                      {campaign.target_count}
                    </td>
                    <td className="px-4 py-3 text-sm text-on-surface-variant">
                      {campaign.created_at
                        ? new Date(campaign.created_at).toLocaleDateString()
                        : "—"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`${base}/campaigns/${campaign.id}`}
                        className="text-sm font-medium text-navy hover:text-navy-light"
                      >
                        View details
                      </Link>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}