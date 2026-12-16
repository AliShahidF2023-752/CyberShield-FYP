/**
 * Warning page content script (W-30, M13).
 *
 * Triggered for domains in company deny-list or verdict High Risk/Malicious.
 * Four actions: Go back / Continue / Report / Pause.
 *
 * SPEC RULE 7: only the domain hash is sent — computed here client-side.
 */

import { computeDomainHash } from "../lib/hash";
import { getState, setState, queueEvent } from "../lib/storage";
function queryVerdictFromBackground(domainHash: string) {
  return new Promise<{ verdict: string; action: string }>((resolve, reject) => {
    chrome.runtime.sendMessage({ type: "QUERY_VERDICT", domainHash }, (response) => {
      if (chrome.runtime.lastError) {
        reject(new Error(chrome.runtime.lastError.message));
        return;
      }
      resolve(response as { verdict: string; action: string });
    });
  });
}

async function checkAndWarn() {
  const state = await getState();

  // Not enrolled or paused → do nothing
  if (!state.enrolled || !state.salt || state.paused) {
    return;
  }

  const url = window.location.href;

  // Compute hash CLIENT-SIDE (spec rule 7)
  let domainHash: string;
  try {
    domainHash = await computeDomainHash(state.salt, url);
  } catch {
    return; // Can't extract domain → no action
  }

  // Query verdict by hash (never sends the URL)
  let verdict;
  try {
    verdict = await queryVerdictFromBackground(domainHash);
  } catch {
    return; // API unreachable → fail open (no warning)
  }

  if (verdict.verdict === "high_risk" || verdict.verdict === "malicious") {
    showWarning(url, domainHash, verdict.verdict);

    // Queue warning_shown event (hash only)
    await queueEvent({
      event_type: "warning_shown",
      domain_hash: domainHash,
      risk_category: verdict.verdict,
      timestamp: Date.now(),
    });
  }
}

function showWarning(url: string, domainHash: string, verdict: string) {
  // Inject warning overlay (W-30)
  const overlay = document.createElement("div");
  overlay.id = "cybershield-warning";
  overlay.innerHTML = `
    <div style="position:fixed;inset:0;background:rgba(0,0,0,0.85);z-index:2147483647;
                display:flex;align-items:center;justify-content:center;font-family:Arial,sans-serif;">
      <div style="background:white;border-radius:12px;padding:32px;max-width:480px;text-align:center;">
        <div style="font-size:48px;margin-bottom:16px;">⚠️</div>
        <h2 style="color:#dc2626;margin:0 0 12px;">Potential Phishing Site Detected</h2>
        <p style="color:#64748b;font-size:14px;margin-bottom:24px;">
          This site has been flagged as <strong>${verdict.replace("_", " ")}</strong>
          by your organisation's security platform.
        </p>
        <div style="display:flex;gap:12px;justify-content:center;flex-wrap:wrap;">
          <button id="cs-go-back" style="padding:12px 24px;background:#16a34a;color:white;
                  border:none;border-radius:6px;font-weight:bold;cursor:pointer;">
            ← Go Back (Safe)
          </button>
          <button id="cs-continue" style="padding:12px 24px;background:#64748b;color:white;
                  border:none;border-radius:6px;cursor:pointer;">
            Continue Anyway
          </button>
          <button id="cs-report" style="padding:12px 24px;background:#dc2626;color:white;
                  border:none;border-radius:6px;font-weight:bold;cursor:pointer;">
            🚨 Report Phishing
          </button>
          <button id="cs-pause" style="padding:12px 24px;background:white;color:#64748b;
                  border:1px solid #e2e8f0;border-radius:6px;cursor:pointer;">
            Pause Protection
          </button>
        </div>
      </div>
    </div>
  `;
  document.documentElement.appendChild(overlay);

  // Wire the four actions (each queues an event with hash only)
  document.getElementById("cs-go-back")?.addEventListener("click", () => {
    void queueEvent({
      event_type: "safe_decision",
      domain_hash: domainHash,
      timestamp: Date.now(),
    });
    window.history.back();
  });

  document.getElementById("cs-continue")?.addEventListener("click", () => {
    void queueEvent({
      event_type: "warning_ignored",
      domain_hash: domainHash,
      timestamp: Date.now(),
    });
    overlay.remove();
  });

  document.getElementById("cs-report")?.addEventListener("click", () => {
    void queueEvent({
      event_type: "threat_reported",
      domain_hash: domainHash,
      timestamp: Date.now(),
    }).then(() => {
      // Notify background only after the event is durably queued.
      chrome.runtime.sendMessage({ type: "FLUSH_NOW" });
    });
    overlay.remove();
  });

  document.getElementById("cs-pause")?.addEventListener("click", () => {
    void setState({ paused: true }); // Local only — suspends warnings for session
    overlay.remove();
  });
}

// Run on document start
void checkAndWarn();
