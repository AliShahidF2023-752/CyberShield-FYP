/**
 * API client — axios instance with auth token injection + refresh on 401.
 */

import axios from "axios";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8001/api/v1";

export const api = axios.create({
  baseURL: API_BASE,
  withCredentials: true, // send refresh cookie
  headers: { "Content-Type": "application/json" },
});

// Inject access token on every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// On 401: try refresh once, then retry; if refresh fails → redirect to session-expired.
// Auth endpoints (login) are EXEMPT — a 401 there is a bad credential, not an
// expired session, and must surface as an inline error on the login form.
const AUTH_EXEMPT = ["/auth/login", "/auth/refresh", "/auth/password-reset"];

function isAuthExempt(url: string | undefined): boolean {
  if (!url) return false;
  return AUTH_EXEMPT.some((p) => url.includes(p));
}

let refreshing: Promise<string | null> | null = null;

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (
      error.response?.status === 401 &&
      !original._retried &&
      !isAuthExempt(original.url)
    ) {
      original._retried = true;

      // Deduplicate concurrent refresh attempts
      if (!refreshing) {
        refreshing = refreshToken()
          .finally(() => {
            refreshing = null;
          });
      }

      const newToken = await refreshing;
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`;
        return api(original);
      }

      // Refresh failed: clear session and go to session-expired page
      localStorage.removeItem("access_token");
      window.location.href = "/session-expired";
    }
    return Promise.reject(error);
  }
);

async function refreshToken(): Promise<string | null> {
  try {
    const response = await axios.post(
      `${API_BASE}/auth/refresh`,
      {},
      { withCredentials: true }
    );
    const token = response.data.access_token;
    localStorage.setItem("access_token", token);
    return token;
  } catch {
    return null;
  }
}

/**
 * Extract a human-readable error message from an API error.
 * FastAPI returns {detail: ...} (string or list of validation errors).
 */
export function apiErrorMessage(e: unknown, fallback = "Something went wrong"): string {
  const err = e as { response?: { data?: { detail?: unknown } }; message?: string };
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg;
  }
  if (err?.message) return err.message;
  return fallback;
}

export default api;