/**
 * Audit log viewer (M15, UC-32/US-31; w_12_audit_log.png).
 *
 * Filters: date, actor, action, resource. CSV/JSON export.
 * Read-only — entries are immutable by construction.
 */

import { useState, useEffect } from "react";
import api from "../../lib/api";

interface AuditEntry {
  id: string;
  actor_type: string;
  actor_id: string | null;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  detail_json: Record<string, unknown> | null;
  occurred_at: string;
}

export default function AuditLogsPage() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [actionFilter, setActionFilter] = useState("");
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    try {
      const params: Record<string, string> = { limit: "200" };
      if (actionFilter) params.action = actionFilter;
      const response = await api.get<AuditEntry[]>("/audit", { params });
      setEntries(response.data);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [actionFilter]);

  async function exportLogs(format: "csv" | "json") {
    const response = await api.get("/audit/export", {
      params: { format },
      responseType: "text",
    });
    const blob = new Blob([response.data], {
      type: format === "csv" ? "text/csv" : "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `audit_log.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="mx-auto max-w-5xl px-6 py-8">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-[var(--foreground)]">📜 Audit Log</h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Append-only trail — entries cannot be edited or deleted
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => void exportLogs("csv")}
            className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-sm"
          >
            Export CSV
          </button>
          <button
            onClick={() => void exportLogs("json")}
            className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-sm"
          >
            Export JSON
          </button>
        </div>
      </div>

      <div className="mb-4">
        <input
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter by action (e.g. campaign.launched)…"
          className="w-full rounded-lg border border-[var(--border)] px-3 py-2 text-sm"
        />
      </div>

      {loading ? (
        <p className="text-sm text-[var(--muted-foreground)]">Loading…</p>
      ) : (
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-left text-xs text-[var(--muted-foreground)]">
              <th className="py-2">Time</th>
              <th className="py-2">Actor</th>
              <th className="py-2">Action</th>
              <th className="py-2">Resource</th>
              <th className="py-2">Detail</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((e) => (
              <tr key={e.id} className="border-b border-[var(--border)]">
                <td className="py-2 whitespace-nowrap text-[var(--muted-foreground)]">
                  {new Date(e.occurred_at).toLocaleString()}
                </td>
                <td className="py-2">{e.actor_type}</td>
                <td className="py-2 font-mono text-xs">{e.action}</td>
                <td className="py-2 text-[var(--muted-foreground)]">{e.resource_type || "—"}</td>
                <td className="py-2 font-mono text-xs text-[var(--muted-foreground)]">
                  {e.detail_json ? JSON.stringify(e.detail_json).slice(0, 60) : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
