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

import { getState, setState, queueEvent, clearQueue } from "../lib/storage";
import { uploadEvents } from "../lib/api";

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

export async function flushEventQueue(): Promise<void> {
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
    const remaining = state.eventQueue.slice(batch.length);
    await setState({ eventQueue: remaining });
  } catch (err) {
    // Queue retained for next flush (offline resilience)
    console.error("Event flush failed, will retry:", err);
  }
}

// ─── Message handling (from popup / content script) ────────────────────

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message.type === "QUEUE_EVENT") {
    void queueEvent(message.event).then(() => {
      const state = getState().then((s) => {
        if (s.eventQueue.length >= BATCH_MAX_EVENTS) {
          void flushEventQueue();
        }
      });
      sendResponse({ queued: true, pending: state });
    });
    return true; // async response
  }

  if (message.type === "FLUSH_NOW") {
    void flushEventQueue().then(() => sendResponse({ flushed: true }));
    return true;
  }

  return false;
});
