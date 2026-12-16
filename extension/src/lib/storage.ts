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

// chrome.storage.local has no transaction primitive. Serialize every
// read-modify-write operation in this module so simultaneous warning actions
// cannot overwrite each other's queued events.
let stateMutation: Promise<void> = Promise.resolve();

function serializeMutation<T>(operation: () => Promise<T>): Promise<T> {
  const result = stateMutation.then(operation);
  stateMutation = result.then(
    () => undefined,
    () => undefined,
  );
  return result;
}

export async function getState(): Promise<ExtensionState> {
  const result = await chrome.storage.local.get("cybershield_state");
  return { ...DEFAULT_STATE, ...(result.cybershield_state || {}) };
}

export async function setState(state: Partial<ExtensionState>): Promise<void> {
  return serializeMutation(async () => {
    const current = await getState();
    await chrome.storage.local.set({
      cybershield_state: { ...current, ...state },
    });
  });
}

export async function queueEvent(event: QueuedEvent): Promise<void> {
  return serializeMutation(async () => {
    const state = await getState();
    await chrome.storage.local.set({
      cybershield_state: {
        ...state,
        eventQueue: [...state.eventQueue, event],
      },
    });
  });
}

export async function clearQueue(): Promise<void> {
  return setState({ eventQueue: [] });
}

/** Remove the oldest uploaded events without overwriting newer arrivals. */
export async function removeQueuedEvents(count: number): Promise<void> {
  return serializeMutation(async () => {
    const state = await getState();
    await chrome.storage.local.set({
      cybershield_state: {
        ...state,
        eventQueue: state.eventQueue.slice(count),
      },
    });
  });
}
