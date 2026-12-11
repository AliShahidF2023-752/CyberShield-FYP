/**
 * 404 page — shown for any unmatched route. Replaces React Router's raw
 * developer error boundary with a branded, user-friendly screen.
 */

import { Link } from "react-router-dom";
import { getStoredUser, homeForRole } from "../lib/auth";

export default function NotFoundPage() {
  const user = getStoredUser();

  return (
    <div className="min-h-screen flex items-center justify-center bg-canvas">
      <div className="max-w-md text-center p-8">
        <div className="mb-4 flex justify-center">
          <span className="material-symbols-outlined text-5xl text-slate-400">explore_off</span>
        </div>
        <h1 className="text-2xl font-bold text-slate-800 mb-2">Page not found</h1>
        <p className="text-slate-500 mb-6">
          The page you&apos;re looking for doesn&apos;t exist or has been moved.
        </p>
        {user ? (
          <Link
            to={homeForRole(user.role)}
            className="inline-block px-4 py-2 bg-navy text-white rounded hover:bg-navy-dark transition-colors"
          >
            Go to your dashboard
          </Link>
        ) : (
          <Link
            to="/login"
            className="inline-block px-4 py-2 bg-navy text-white rounded hover:bg-navy-dark transition-colors"
          >
            Go to login
          </Link>
        )}
      </div>
    </div>
  );
}