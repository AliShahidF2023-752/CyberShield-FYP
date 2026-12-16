/**
 * API client (spec rule 7: payloads contain ONLY domain hashes).
 *
 * SECURITY: no function in this file accepts a URL parameter.
 * The caller computes the hash first (lib/hash.ts), then calls these.
 */

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8001/api/v1";

export interface EnrolResult {
  status: "enrolled" | "declined";
  message: string;
  instance_id?: string;
}

export interface Policy {
  salt: string;
  policy: {
    deny_list: string[];
    allow_list: string[];
    default_action: string;
  };
  batch_interval_seconds: number;
  batch_max_events: number;
}

export interface VerdictResult {
  verdict: string;
  action: string;
}

export interface EventPayload {
  event_type: string;
  domain_hash: string;
  risk_category?: string;
  policy_action?: string;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = await chrome.storage.local.get("access_token");
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token.access_token) {
    headers["Authorization"] = `Bearer ${token.access_token}`;
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    throw new Error(`API error: ${response.status}`);
  }
  return response.json() as Promise<T>;
}

/** Enrol with token + consent. NO URL involved. */
export async function enrol(
  token: string,
  instanceId: string,
  consentConfirmed: boolean,
  version: string
): Promise<EnrolResult> {
  return request<EnrolResult>("/browser/enrol", {
    method: "POST",
    body: JSON.stringify({
      token,
      extension_instance_id: instanceId,
      consent_confirmed: consentConfirmed,
      extension_version: version,
    }),
  });
}

/** Fetch policy + salt. */
export async function fetchPolicy(): Promise<Policy> {
  return request<Policy>("/browser/policy");
}

/** Query verdict by domain hash ONLY. No URL parameter exists. */
export async function queryVerdict(domainHash: string): Promise<VerdictResult> {
  return request<VerdictResult>("/browser/verdict", {
    method: "POST",
    body: JSON.stringify({ domain_hash: domainHash }),
  });
}

/** Upload event batch. Payloads contain only hashes. */
export async function uploadEvents(events: EventPayload[]): Promise<{ recorded: number }> {
  return request<{ recorded: number }>("/browser/events", {
    method: "POST",
    body: JSON.stringify({ events }),
  });
}
