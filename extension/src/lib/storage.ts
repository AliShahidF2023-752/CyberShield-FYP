/**
 * Storage wrapper (chrome.storage.local).
 *
 * Stores ONLY: salt, enrolment state, event queue, pause flag.
 * Never stores URLs or browsing history.
 */

export interface ExtensionState {
  enrolled: boolean;
  instanceId: string | null;
  salt: string | null;
  paused: boolean;
  eventQueue: QueuedEvent[];
}

export interface QueuedEvent {
  event_type: "warning_shown" | "warning_ignored" | "safe_decision" | "threat_reported";
  domain_hash: string;
  risk_category?: string;
  policy_action?: string;
  timestamp: number;
}

const DEFAULT_STATE: ExtensionState = {
  enrolled: false,
  instanceId: null,
  salt: null,
  paused: false,
  eventQueue: [],
};

export async function getState(): Promise<ExtensionState> {
  const result = await chrome.storage.local.get("cybershield_state");
  return { ...DEFAULT_STATE, ...(result.cybershield_state || {}) };
}

export async function setState(state: Partial<ExtensionState>): Promise<void> {
  const current = await getState();
  await chrome.storage.local.set({
    cybershield_state: { ...current, ...state },
  });
}

export async function queueEvent(event: QueuedEvent): Promise<void> {
  const state = await getState();
  state.eventQueue.push(event);
  await setState({ eventQueue: state.eventQueue });
}

export async function clearQueue(): Promise<void> {
  await setState({ eventQueue: [] });
}
