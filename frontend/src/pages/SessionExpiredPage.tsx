/**
 * W-25: Session expired (401) page — shown when the access token expires
 * and refresh fails. Centered card with re-login CTA.
 */

import { Link } from "react-router-dom";

export default function SessionExpiredPage() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-canvas px-4">
      <div className="w-full max-w-lg">
        <div className="bg-surface border border-border rounded-card shadow-sm p-8 flex flex-col items-center text-center gap-6">
          {/* Icon + badge */}
          <div className="flex flex-col items-center gap-4">
            <div className="w-14 h-14 rounded-full bg-risk-medium-container flex items-center justify-center">
              <span
                className="material-symbols-outlined text-[30px] text-risk-medium"
                aria-hidden="true"
              >
                schedule
              </span>
            </div>
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-risk-medium-container text-risk-medium text-xs font-medium">
              <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                warning
              </span>
              Error 401 · Session expired
            </span>
          </div>

          {/* Copy */}
          <div className="flex flex-col gap-2">
            <h1 className="text-2xl font-semibold text-on-surface">Your session has expired</h1>
            <p className="text-sm text-on-surface-variant">
              For your security, you were automatically signed out after 30 minutes of
              inactivity. Please sign in again to continue.
            </p>
          </div>

          {/* Primary action */}
          <Link
            to="/login"
            className="inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-card bg-navy text-white font-medium hover:opacity-90 transition-colors"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              login
            </span>
            Sign in again
          </Link>
        </div>
      </div>
    </div>
  );
}