/**
 * Notifications centre (M15, UC-33; US-32).
 *
 * Lists in-app notifications; mark-read / mark-all-read.
 * Types: campaign_completed, high_risk_employee, overdue_training,
 * report_ready, policy_changed.
 */

import { useState, useEffect } from "react";
import api from "../../lib/api";

interface Notification {
  id: string;
  notification_type: string;
  title: string;
  body: string | null;
  read_at: string | null;
  resource_type: string | null;
  created_at: string;
}

// Material Symbols ligatures (self-hosted) — consistent with the rest of the app.
const TYPE_ICONS: Record<string, string> = {
  campaign_completed: "check_circle",
  high_risk_employee: "warning",
  overdue_training: "schedule",
  report_ready: "description",
  policy_changed: "policy",
  training_assigned: "school",
  campaign_approved: "thumb_up",
  campaign_rejected: "thumb_down",
};

export default function NotificationsPage() {
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const response = await api.get<Notification[]>("/notifications", {
        params: { unread_only: unreadOnly },
      });
      setNotifications(response.data);
    } catch {
      // N15: surface fetch failures instead of silently ignoring them.
      setError("Could not load notifications. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [unreadOnly]);

  async function markRead(id: string) {
    await api.post(`/notifications/${id}/read`);
    void load();
  }

  async function markAllRead() {
    await api.post("/notifications/read-all");
    void load();
  }

  return (
    <div className="mx-auto max-w-3xl px-6 py-8">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-navy">Notifications</h1>
          <p className="text-sm text-[var(--muted-foreground)]">
            Campaign results, risk alerts, training reminders and policy changes
          </p>
        </div>
        <div className="flex gap-2">
          <label className="flex items-center gap-2 text-sm text-[var(--muted-foreground)]">
            <input
              type="checkbox"
              checked={unreadOnly}
              onChange={(e) => setUnreadOnly(e.target.checked)}
            />
            Unread only
          </label>
          <button
            onClick={() => void markAllRead()}
            className="rounded-lg border border-[var(--border)] px-3 py-1.5 text-sm"
          >
            Mark all read
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-4 rounded border border-red-300 bg-red-50 p-3 text-sm text-red-700" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-[var(--muted-foreground)]">Loading…</p>
      ) : notifications.length === 0 ? (
        <p className="text-sm text-[var(--muted-foreground)]">No notifications.</p>
      ) : (
        <ul className="space-y-2">
          {notifications.map((n) => (
            <li
              key={n.id}
              className={`rounded-lg border p-4 ${
                n.read_at
                  ? "border-[var(--border)] bg-[var(--card)]"
                  : "border-[var(--accent)] bg-[var(--accent)]/5"
              }`}
            >
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="text-sm font-medium text-[var(--foreground)] flex items-center gap-1.5">
                    <span className="material-symbols-outlined text-[18px] text-[var(--muted-foreground)]">
                      {TYPE_ICONS[n.notification_type] || "pin_drop"}
                    </span>
                    {n.title}
                  </p>
                  {n.body && (
                    <p className="mt-1 text-sm text-[var(--muted-foreground)]">{n.body}</p>
                  )}
                  <p className="mt-1 text-xs text-[var(--muted-foreground)]">
                    {new Date(n.created_at).toLocaleString()}
                  </p>
                </div>
                {!n.read_at && (
                  <button
                    onClick={() => void markRead(n.id)}
                    className="shrink-0 rounded px-2 py-1 text-xs text-[var(--accent)]"
                  >
                    Mark read
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
