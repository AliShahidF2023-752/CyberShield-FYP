/**
 * W-04: Consent notice modal — first-login employee privacy notice.
 *
 * Shown when GET /me/consent returns show_notice=true. Employee must
 * check the acknowledgement box before "Accept and continue" enables.
 * Backend: POST /me/consent {accepted: bool}
 */

import { useState } from "react";
import api from "../lib/api";

interface ConsentNoticeProps {
  onResolved: () => void;
}

export default function ConsentNoticeModal({ onResolved }: ConsentNoticeProps) {
  const [checked, setChecked] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleDecision(accepted: boolean) {
    setSubmitting(true);
    setError(null);
    try {
      await api.post("/me/consent", { accepted });
      onResolved();
    } catch {
      setError("Could not record your decision. Please try again.");
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="consent-title"
    >
      <div className="w-full max-w-lg bg-surface border border-border rounded-card shadow-sm p-8 flex flex-col gap-6 max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex flex-col items-center text-center gap-2">
          <div className="w-12 h-12 rounded-card bg-navy flex items-center justify-center text-white">
            <span className="material-symbols-outlined text-[28px]" aria-hidden="true">
              shield_lock
            </span>
          </div>
          <p className="text-xs font-medium text-on-surface-variant uppercase tracking-wide">
            First-time sign in • Employee privacy notice
          </p>
          <h1 id="consent-title" className="text-2xl font-semibold text-on-surface">
            Before you continue
          </h1>
          <p className="text-sm text-on-surface-variant">
            Your organisation uses CyberShield to run periodic phishing simulations and
            short security training. Please review how your training data is handled.
          </p>
        </div>

        {/* Notice items */}
        <div className="flex flex-col gap-4">
          <NoticeItem
            icon="analytics"
            title="What is measured"
            body="We record whether a simulated email is opened, if a link is clicked, time to click, and whether you report the email."
          />
          <NoticeItem
            icon="lock"
            title="Real passwords are never stored"
            body="If you interact with a simulated sign-in page, anything you type is discarded immediately and never logged or stored."
          />
          <NoticeItem
            icon="visibility"
            title="Who can see results"
            body="Your individual results and training progress are visible only to you and your organisation's designated CyberShield administrator."
          />
          <NoticeItem
            icon="schedule"
            title="Data retention"
            body="Simulation and training records are retained for 24 months, after which they are automatically removed."
          />
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-card border border-risk-high bg-risk-high-container px-4 py-3 text-sm"
          >
            {error}
          </div>
        )}

        {/* Acknowledgement + actions */}
        <div className="flex flex-col gap-4">
          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="checkbox"
              checked={checked}
              onChange={(e) => setChecked(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-border text-navy focus:ring-navy"
            />
            <span className="text-sm text-on-surface">
              I have read and understood this notice
            </span>
          </label>

          <div className="flex gap-3">
            <button
              type="button"
              onClick={() => void handleDecision(false)}
              disabled={submitting}
              className="flex-1 px-4 py-2.5 rounded-card border border-border text-sm font-medium text-on-surface-variant hover:bg-canvas disabled:opacity-50 transition-colors"
            >
              Decline
            </button>
            <button
              type="button"
              onClick={() => void handleDecision(true)}
              disabled={!checked || submitting}
              className="flex-1 px-4 py-2.5 rounded-card bg-navy text-white text-sm font-medium hover:opacity-90 disabled:opacity-50 transition-colors"
            >
              {submitting ? "Saving…" : "Accept and continue"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function NoticeItem({ icon, title, body }: { icon: string; title: string; body: string }) {
  return (
    <div className="flex items-start gap-3">
      <div className="w-9 h-9 rounded-card bg-primary-container flex items-center justify-center shrink-0">
        <span className="material-symbols-outlined text-[20px] text-on-primary-container" aria-hidden="true">
          {icon}
        </span>
      </div>
      <div>
        <h2 className="text-sm font-semibold text-on-surface">{title}</h2>
        <p className="text-sm text-on-surface-variant mt-0.5">{body}</p>
      </div>
    </div>
  );
}