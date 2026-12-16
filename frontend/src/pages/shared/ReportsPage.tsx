/**
 * Reports page (M15, UC-30; W-24).
 *
 * 8 report types; PDF/CSV/JSON; job list + download.
 */

import { useState, useEffect } from "react";
import api, { apiErrorMessage } from "../../lib/api";
import { getStoredUser } from "../../lib/auth";

interface ReportJob {
  id: string;
  report_type: string;
  status: string;
  output_path: string | null;
  created_at: string;
}

const REPORT_TYPES = [
  { value: "campaign_results", label: "Campaign Results" },
  { value: "employee_risk", label: "Employee Risk" },
  { value: "team", label: "Team Awareness" },
  { value: "department", label: "Department" },
  { value: "organisation", label: "Organisation" },
  { value: "csr_digital_safety", label: "CSR Digital Safety" },
  { value: "estimated_cost_saving", label: "Estimated Cost Saving (ESTIMATE)" },
  { value: "executive_summary", label: "Executive Summary" },
  // N13 — Reporting V2 (three-section reports with the 1.4 disclaimer)
  { value: "individual_v2", label: "Individual Readiness (V2)" },
  { value: "organisation_v2", label: "Organisation Readiness (V2)" },
];

const FORMATS = ["pdf", "csv", "json"] as const;

export default function ReportsPage() {
  const user = getStoredUser();
  const isPersonalOnly = !user || user.role === "employee";
  const availableTypes = isPersonalOnly
    ? REPORT_TYPES.filter((t) => t.value === "individual_v2" || t.value === "employee_risk")
    : REPORT_TYPES;

  const [jobs, setJobs] = useState<ReportJob[]>([]);
  const [reportType, setReportType] = useState(availableTypes[0].value);
  const [format, setFormat] = useState<(typeof FORMATS)[number]>("csv");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      const response = await api.get<ReportJob[]>("/reports");
      setJobs(response.data);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function createReport() {
    setCreating(true);
    setError(null);
    try {
      await api.post("/reports", {
        report_type: reportType,
        format,
        parameters: {},
      });
      void load();
    } catch (e) {
      setError(apiErrorMessage(e, "Report creation failed — check your permissions"));
    } finally {
      setCreating(false);
    }
  }

  async function download(job: ReportJob) {
    const response = await api.get(`/reports/${job.id}/download`, {
      responseType: "blob",
    });
    const url = URL.createObjectURL(response.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = job.output_path?.split("/").pop() || "report";
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="mx-auto max-w-4xl px-6 py-8">
      <h1 className="text-2xl font-semibold text-navy">Reports</h1>
      <p className="mb-6 text-sm text-[var(--muted-foreground)]">
        Generate and download awareness reports. Every export is audit-logged.
      </p>

      {/* Create form */}
      <div className="mb-8 rounded-lg border border-[var(--border)] bg-[var(--card)] p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="mb-1 block text-xs text-[var(--muted-foreground)]">Report type</label>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="rounded-lg border border-[var(--border)] bg-[var(--card)] px-3 py-2 text-sm"
            >
              {availableTypes.map((t) => (
                <option key={t.value} value={t.value}>{t.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-[var(--muted-foreground)]">Format</label>
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value as (typeof FORMATS)[number])}
              className="rounded-lg border border-[var(--border)] bg-[var(--card)] px-3 py-2 text-sm"
            >
              {FORMATS.map((f) => (
                <option key={f} value={f}>{f.toUpperCase()}</option>
              ))}
            </select>
          </div>
          <button
            onClick={() => void createReport()}
            disabled={creating}
            className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-foreground)] disabled:opacity-50"
          >
            {creating ? "Generating…" : "Generate"}
          </button>
        </div>
        {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      </div>

      {/* Job list */}
      <h2 className="mb-3 text-sm font-semibold text-[var(--foreground)]">Recent reports</h2>
      {jobs.length === 0 ? (
        <p className="text-sm text-[var(--muted-foreground)]">No reports yet.</p>
      ) : (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-left text-xs text-[var(--muted-foreground)]">
              <th className="py-2">Type</th>
              <th className="py-2">Status</th>
              <th className="py-2">Created</th>
              <th className="py-2" />
            </tr>
          </thead>
          <tbody>
            {jobs.map((job) => (
              <tr key={job.id} className="border-b border-[var(--border)]">
                <td className="py-2">{REPORT_TYPES.find((t) => t.value === job.report_type)?.label || job.report_type}</td>
                <td className="py-2">
                  <span className={job.status === "completed" ? "text-green-600" : "text-amber-600"}>
                    {job.status}
                  </span>
                </td>
                <td className="py-2 text-[var(--muted-foreground)]">
                  {new Date(job.created_at as unknown as string).toLocaleString()}
                </td>
                <td className="py-2 text-right">
                  {job.status === "completed" && (
                    <button
                      onClick={() => void download(job)}
                      className="rounded px-2 py-1 text-xs text-[var(--accent)]"
                    >
                      Download
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
