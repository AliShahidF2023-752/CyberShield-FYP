/**
 * W-22: Templates and modules — phishing template library (super admin).
 *
 * Lists templates with approval status, scenario type, difficulty.
 * Backend: GET /campaigns/templates (tenant-scoped, super admin sees all).
 */

import { useState, useEffect } from "react";
import api from "../../lib/api";

interface Template {
  id: string;
  name: string;
  scenario_type: string;
  subject: string;
  approval_status: string;
  difficulty: number;
  llm_generated: boolean;
}

const SCENARIO_LABELS: Record<string, string> = {
  credential_harvest: "Credential harvest",
  malicious_link: "Malicious link",
  inert_attachment: "Inert attachment",
  qr_code: "QR code",
  business_email_compromise: "Business email compromise",
  banking_scam: "Banking scam",
  otp_scam: "OTP scam",
  social_media_scam: "Social media scam",
};

const APPROVAL_COLORS: Record<string, string> = {
  draft: "bg-blue-100 text-blue-800",
  pending: "bg-amber-100 text-amber-800",
  approved: "bg-green-100 text-green-800",
  archived: "bg-slate-200 text-slate-500 line-through",
};

const APPROVAL_LABELS: Record<string, string> = {
  draft: "Draft",
  pending: "Pending",
  approved: "Approved",
  archived: "Archived",
};

export default function TemplatesModulesPage() {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      setLoading(true);
      setError(null);
      try {
        const params = filter ? `?approval_status=${filter}` : "";
        const response = await api.get<Template[]>(`/campaigns/templates${params}`);
        setTemplates(response.data);
      } catch {
        setError("Could not load templates.");
      } finally {
        setLoading(false);
      }
    })();
  }, [filter]);

  if (error) {
    return (
      <div className="p-8">
        <p className="text-sm text-red-600">{error}</p>
      </div>
    );
  }

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-navy">Templates and modules</h1>
        <p className="text-sm text-on-surface-variant mt-1">
          Phishing simulation templates and training modules.
        </p>
      </div>

      {/* Filter */}
      <div className="flex items-center gap-3">
        <label htmlFor="status-filter" className="text-sm font-medium text-on-surface-variant">
          Filter by status:
        </label>
        <select
          id="status-filter"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="px-3 py-2 rounded-card border border-border bg-surface text-sm focus:border-navy focus:outline-none focus:ring-2 focus:ring-navy/20"
        >
          <option value="">All</option>
          <option value="draft">Draft</option>
          <option value="pending">Pending</option>
          <option value="approved">Approved</option>
          <option value="archived">Archived</option>
        </select>
      </div>

      {/* Template list */}
      {loading ? (
        <div className="bg-surface border border-border rounded-card p-12 text-center">
          <p className="text-sm text-on-surface-variant">Loading templates…</p>
        </div>
      ) : templates.length === 0 ? (
        <div className="bg-surface border border-border rounded-card p-12 text-center">
          <span className="material-symbols-outlined text-5xl text-outline mb-3">library_books</span>
          <p className="text-sm text-on-surface-variant">
            No templates found. Create your first template to get started.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {templates.map((t) => (
            <article
              key={t.id}
              className="bg-surface border border-border rounded-card p-5 flex flex-col gap-3"
            >
              <header className="flex items-start justify-between gap-2">
                <h3 className="text-sm font-semibold text-navy leading-snug">{t.name}</h3>
                <span
                  className={`shrink-0 px-2 py-0.5 rounded-full text-xs font-medium ${APPROVAL_COLORS[t.approval_status] ?? "bg-slate-100 text-slate-700"}`}
                >
                  {APPROVAL_LABELS[t.approval_status] ?? t.approval_status}
                </span>
              </header>

              <div className="flex flex-col gap-1.5 text-xs text-on-surface-variant">
                <div className="flex items-center gap-2">
                  <span className="material-symbols-outlined text-[16px]">category</span>
                  {SCENARIO_LABELS[t.scenario_type] ?? t.scenario_type}
                </div>
                <div className="flex items-center gap-2">
                  <span className="material-symbols-outlined text-[16px]">mail</span>
                  <span className="truncate">{t.subject}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="material-symbols-outlined text-[16px]">signal_cellular_alt</span>
                  Difficulty {t.difficulty}/5
                </div>
                {t.llm_generated && (
                  <div className="flex items-center gap-2 text-tertiary">
                    <span className="material-symbols-outlined text-[16px]">auto_awesome</span>
                    AI-generated
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}