/**
 * Public certificate verification page (N10 — Part 5.5).
 *
 * UNAUTHENTICATED. Anyone with a verification code can check whether a
 * certificate is valid or revoked, and see its title + issue date. The holder's
 * name is shown ONLY if the holder allowed public display.
 *
 * Footer: "This certificate records completion of CyberShield training. It is
 * not a professional accreditation."
 */

import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import api from "../lib/api";

interface VerifyResult {
  valid: boolean;
  revoked?: boolean;
  revoked_reason?: string | null;
  reason?: string;
  type?: string;
  title?: string | null;
  issued_at?: string;
  holder_name?: string | null;
  footer?: string;
}

export default function VerifyCertificatePage() {
  const { code } = useParams<{ code: string }>();
  const [result, setResult] = useState<VerifyResult | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const resp = await api.get(`/verify/${code}`);
        if (!cancelled) setResult(resp.data);
      } catch {
        if (!cancelled) setResult({ valid: false, reason: "not_found" });
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [code]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--background)] p-6">
      <div className="w-full max-w-md rounded-lg border border-[var(--border)] bg-[var(--card)] p-6">
        <div className="mb-4 text-center">
          <div className="text-2xl">🛡️</div>
          <h1 className="mt-1 text-lg font-semibold">Certificate Verification</h1>
          <p className="text-xs text-[var(--muted-foreground)]">CyberShield</p>
        </div>

        {loading && (
          <div className="py-6 text-center text-sm text-[var(--muted-foreground)]">
            Checking…
          </div>
        )}

        {!loading && result && !result.valid && (
          <div className="rounded border border-red-300 bg-red-50 p-4 text-center">
            <div className="text-2xl">❌</div>
            <div className="mt-1 text-sm font-medium text-red-700">
              {result.reason === "not_found"
                ? "No certificate found with this code."
                : "This certificate has been revoked."}
            </div>
            {result.revoked_reason && (
              <div className="mt-1 text-xs text-red-600">Reason: {result.revoked_reason}</div>
            )}
          </div>
        )}

        {!loading && result && result.valid && (
          <div className="space-y-3">
            <div className="rounded border border-green-300 bg-green-50 p-4 text-center">
              <div className="text-2xl">✅</div>
              <div className="mt-1 text-sm font-medium text-green-800">
                Valid certificate
              </div>
            </div>
            <div className="space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-[var(--muted-foreground)]">Title</span>
                <span className="font-medium">{result.title}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--muted-foreground)]">Type</span>
                <span className="capitalize">{result.type}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--muted-foreground)]">Issued</span>
                <span>
                  {result.issued_at ? new Date(result.issued_at).toLocaleDateString() : "—"}
                </span>
              </div>
              {result.holder_name && (
                <div className="flex justify-between">
                  <span className="text-[var(--muted-foreground)]">Holder</span>
                  <span className="font-medium">{result.holder_name}</span>
                </div>
              )}
            </div>
          </div>
        )}

        <div className="mt-5 border-t border-[var(--border)] pt-3 text-center text-xs text-[var(--muted-foreground)]">
          {result?.footer ??
            "This certificate records completion of CyberShield training. It is not a professional accreditation."}
        </div>
      </div>
    </div>
  );
}