/**
 * URL Scanner page (W-16) — employee-facing link checker.
 *
 * Employees paste a URL, get a verdict + score + findings.
 * Rate limited to 20 scans/hour per user (enforced by API).
 */

import { useState } from "react";
import { Link } from "react-router-dom";
import api from "../../lib/api";

interface ScanResult {
  id: string;
  verdict: string;
  score: number;
  confidence: string;
  normalized_url: string;
  findings: { feature: string; weight: number; detail: string }[];
  recommendations: string[];
  scanner_version: string;
}

const VERDICT_COLORS: Record<string, string> = {
  safe: "#16a34a",
  unknown: "#6b7280",
  low_risk: "#65a30d",
  suspicious: "#d97706",
  high_risk: "#ea580c",
  malicious: "#dc2626",
};

// Spec 1.4: user-facing verdict labels. The internal enum may keep "safe", but
// the UI never shows "Safe" — it shows "No strong indicators found". Risk tiers
// are re-skinned to readiness-style language.
const VERDICT_LABELS: Record<string, string> = {
  safe: "No strong indicators found",
  unknown: "Unknown",
  low_risk: "Low concern",
  suspicious: "Suspicious",
  high_risk: "High concern",
  malicious: "Likely malicious",
};

export default function UrlScannerPage() {
  const [url, setUrl] = useState("");
  const [result, setResult] = useState<ScanResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleScan = async () => {
    if (!url.trim()) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const response = await api.post<ScanResult>("/url-scans", { url: url.trim() });
      setResult(response.data);
    } catch (err: unknown) {
      const msg =
        err && typeof err === "object" && "response" in err
          ? (err as { response?: { status?: number; data?: { detail?: string } } }).response?.data?.detail
          : null;
      if (msg) {
        setError(msg);
      } else {
        setError("Scan failed. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl px-6 py-8">
      <h1 className="text-2xl font-semibold text-navy">URL Scanner</h1>
      <p className="mb-6 text-sm text-[var(--muted-foreground)]">
        Check a link before clicking. Paste any URL and we&apos;ll analyse it for phishing indicators.
      </p>

      <div className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
        <label className="mb-2 block text-sm font-medium" htmlFor="url-input">
          URL to check
        </label>
        <div className="flex flex-col sm:flex-row gap-2">
          <input
            id="url-input"
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://example.com/suspicious-link"
            className="flex-1 rounded border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm font-mono"
            onKeyDown={(e) => e.key === "Enter" && void handleScan()}
          />
          <button
            onClick={() => void handleScan()}
            disabled={loading || !url.trim()}
            className="rounded bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50 sm:w-auto w-full"
          >
            {loading ? "Scanning…" : "Scan"}
          </button>
        </div>
        <p className="mt-2 text-xs text-[var(--muted-foreground)]">
          Rate limit: 20 scans per hour. URLs are stored as salted hashes only — never in plain text.
        </p>
      </div>

      {error && (
        <div className="mb-4 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      {result && (
        <div className="rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
          <div className="mb-4 flex items-center gap-3">
            <span
              className="inline-block h-4 w-4 rounded-full"
              style={{ background: VERDICT_COLORS[result.verdict] || "#6b7280" }}
            />
            <span className="text-lg font-semibold">
              {VERDICT_LABELS[result.verdict] || result.verdict}
            </span>
            <span className="text-sm text-[var(--muted-foreground)]">
              Score: {result.score}/100 · Confidence: {result.confidence}
            </span>
          </div>

          {result.findings.length > 0 && (
            <div>
              <h3 className="mb-2 text-sm font-semibold">Why we think so</h3>
              <ul className="space-y-1">
                {result.findings.map((f, i) => (
                  <li key={i} className="flex items-start gap-2 text-sm">
                    <span className="inline-block h-2 w-2 mt-1.5 rounded-full bg-[var(--accent)] shrink-0" />
                    <span className="font-medium">{f.feature}</span>
                    <span className="text-[var(--muted-foreground)]">
                      (+{f.weight}) — {f.detail}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {result.findings.length === 0 && (
            <p className="text-sm text-[var(--muted-foreground)]">
              No suspicious indicators found.
            </p>
          )}

          {/* Spec 1.2a reachability: every analyser result offers the journey. */}
          <div className="mt-5 border-t border-[var(--border)] pt-4">
            <Link
              to={`/my/journey?url=${encodeURIComponent(url)}`}
              className="inline-block rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark"
            >
              Start a Resilience Journey with this link →
            </Link>
            <p className="mt-2 text-xs text-[var(--muted-foreground)]">
              A detection never ends with a verdict — it starts an improvement journey.
            </p>
          </div>
        </div>
      )}

      <div className="mt-6 rounded-lg border border-[var(--border)] bg-[var(--card)] p-4">
        <h3 className="mb-2 text-sm font-semibold">What we check</h3>
        <ul className="space-y-1 text-sm text-[var(--muted-foreground)]">
          <li>• Brand name spoofing (e.g. google.evil.com)</li>
          <li>• Typosquatting (e.g. paypa1.com, g00gle.com)</li>
          <li>• Suspicious keywords (login, verify, secure, urgent)</li>
          <li>• URL shorteners (bit.ly, tinyurl, etc.)</li>
          <li>• Excessive subdomain depth</li>
          <li>• Punycode / homograph attacks</li>
          <li>• Private/reserved IP addresses</li>
        </ul>
      </div>
    </div>
  );
}