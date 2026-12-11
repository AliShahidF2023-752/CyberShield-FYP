/**
 * Access denied page — shown when RBAC guard rejects a role.
 */

import { Link } from "react-router-dom";
import { getStoredUser, homeForRole } from "../lib/auth";

export default function DeniedPage() {
  const user = getStoredUser();

  return (
    <div className="min-h-screen flex items-center justify-center bg-canvas">
      <div className="max-w-md text-center p-8">
        <div className="mb-4 flex justify-center">
          <span className="material-symbols-outlined text-5xl text-slate-400">lock</span>
        </div>
        <h1 className="text-2xl font-bold text-slate-800 mb-2">Access denied</h1>
        <p className="text-slate-500 mb-6">
          You don&apos;t have permission to view this page.
        </p>
        {user && (
          <Link
            to={homeForRole(user.role)}
            className="inline-block px-4 py-2 bg-navy text-white rounded hover:bg-navy-dark transition-colors"
          >
            Go to your dashboard
          </Link>
        )}
      </div>
    </div>
  );
}