/**
 * Client organisations page (W-21).
 *
 * Super-admin view of all client organisations with aggregates.
 * Aggregates only — no personal data (US-33 AC1).
 */

import { useState, useEffect } from "react";
import api from "../../lib/api";

interface CompanyAggregates {
  id: string;
  name: string;
  active: boolean;
  employee_count: number;
  campaign_count: number;
  click_rate: number | null;
}

interface PlatformOverview {
  total_companies: number;
  active_companies: number;
  suspended_companies: number;
  total_employees: number;
  total_managers: number;
  total_campaigns: number;
  active_campaigns: number;
  avg_click_rate: number | null;
  companies: CompanyAggregates[];
}

export default function OrganisationsPage() {
  const [data, setData] = useState<PlatformOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const response = await api.get<PlatformOverview>("/platform/overview");
        setData(response.data);
      } catch {
        setError("Could not load organisations. Please try again.");
      } finally {
        setLoading(false);
      }
    }
    void load();
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <span className="material-symbols-outlined animate-spin text-navy">progress_activity</span>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="rounded-card border border-error-container bg-error-container p-4 text-on-error-container">
        {error || "No data available."}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold text-navy">Client organisations</h1>
        <p className="mt-1 text-sm text-on-surface-variant">
          {data.total_companies} organisations · {data.active_companies} active ·{" "}
          {data.suspended_companies} suspended
        </p>
      </div>

      {/* Platform stats */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <div className="rounded-card border border-border bg-surface p-4">
          <div className="text-2xl font-semibold text-navy">{data.total_employees}</div>
          <div className="mt-1 text-sm text-on-surface-variant">Total employees</div>
        </div>
        <div className="rounded-card border border-border bg-surface p-4">
          <div className="text-2xl font-semibold text-navy">{data.total_managers}</div>
          <div className="mt-1 text-sm text-on-surface-variant">Managers</div>
        </div>
        <div className="rounded-card border border-border bg-surface p-4">
          <div className="text-2xl font-semibold text-navy">{data.total_campaigns}</div>
          <div className="mt-1 text-sm text-on-surface-variant">Campaigns</div>
        </div>
        <div className="rounded-card border border-border bg-surface p-4">
          <div className="text-2xl font-semibold text-navy">
            {data.avg_click_rate !== null ? `${(data.avg_click_rate * 100).toFixed(1)}%` : "—"}
          </div>
          <div className="mt-1 text-sm text-on-surface-variant">Avg click rate</div>
        </div>
      </div>

      {/* Companies table */}
      <div className="overflow-hidden rounded-card border border-border bg-surface">
        <table className="w-full">
          <thead className="border-b border-border bg-canvas">
            <tr>
              <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Organisation
              </th>
              <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Status
              </th>
              <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Employees
              </th>
              <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Campaigns
              </th>
              <th className="px-4 py-3 text-right text-xs font-medium uppercase tracking-wider text-on-surface-variant">
                Click rate
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data.companies.map((company) => (
              <tr key={company.id} className="hover:bg-canvas">
                <td className="px-4 py-3 font-medium text-navy">{company.name}</td>
                <td className="px-4 py-3">
                  <span
                    className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      company.active
                        ? "bg-risk-low-container text-risk-low"
                        : "bg-error-container text-on-error-container"
                    }`}
                  >
                    {company.active ? "Active" : "Suspended"}
                  </span>
                </td>
                <td className="px-4 py-3 text-right text-sm text-on-surface">
                  {company.employee_count}
                </td>
                <td className="px-4 py-3 text-right text-sm text-on-surface">
                  {company.campaign_count}
                </td>
                <td className="px-4 py-3 text-right text-sm text-on-surface-variant">
                  {company.click_rate !== null ? `${(company.click_rate * 100).toFixed(1)}%` : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}