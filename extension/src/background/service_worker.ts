/**
 * Background service worker (M13).
 *
 * Responsibilities:
 * - Verdict queries (by domain hash only)
 * - Event batching: queue, flush every 30s or 10 events
 * - Alarm-based periodic flush
 *
 * SPEC RULE 7: only salted domain hashes leave the browser.
 */

import { getState, queueEvent, removeQueuedEvents } from "../lib/storage";
import { queryVerdict, uploadEvents } from "../lib/api";

const BATCH_INTERVAL_SECONDS = 30;
const BATCH_MAX_EVENTS = 10;

// ─── Alarm setup ───────────────────────────────────────────────────────

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create("flush-events", {
    periodInMinutes: BATCH_INTERVAL_SECONDS / 60,
  });
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "flush-events") {
    void flushEventQueue();
  }
});

// ─── Event batching ────────────────────────────────────────────────────

let flushInFlight: Promise<void> | null = null;

async function runFlushEventQueue(): Promise<void> {
  const state = await getState();
  if (!state.enrolled || state.eventQueue.length === 0) {
    return;
  }

  const batch = state.eventQueue.slice(0, BATCH_MAX_EVENTS);

  try {
    await uploadEvents(
      batch.map((e) => ({
        event_type: e.event_type,
        domain_hash: e.domain_hash,
        risk_category: e.risk_category,
        policy_action: e.policy_action,
      }))
    );

    // Remove flushed events from queue
    await removeQueuedEvents(batch.length);
  } catch (err) {
    // Queue retained for next flush (offline resilience)
    console.error("Event flush failed, will retry:", err);
  }
}

export function flushEventQueue(): Promise<void> {
  if (flushInFlight) {
    return flushInFlight;
  }

  const flush = runFlushEventQueue();
  let inFlight: Promise<void>;
  inFlight = flush.finally(() => {
    if (flushInFlight === inFlight) {
      flushInFlight = null;
    }
  });
  flushInFlight = inFlight;
  return inFlight;
}

// ─── Message handling (from popup / content script) ────────────────────

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message.type === "QUEUE_EVENT") {
    void queueEvent(message.event).then(() => {
      return getState().then((state) => {
        if (state.eventQueue.length >= BATCH_MAX_EVENTS) {
          void flushEventQueue();
        }
        sendResponse({ queued: true, pending: state.eventQueue.length });
      });
    });
    return true; // async response
  }

  if (message.type === "FLUSH_NOW") {
    void flushEventQueue().then(() => sendResponse({ flushed: true }));
    return true;
  }

  if (message.type === "QUERY_VERDICT") {
    void queryVerdict(message.domainHash)
      .then((verdict) => sendResponse(verdict))
      .catch(() => sendResponse({ verdict: "unknown", action: "warn" }));
    return true;
  }

  return false;
});
