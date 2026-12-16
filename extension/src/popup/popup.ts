/**
 * Popup script (W-31): enrolment with token + privacy summary + consent.
 *
 * US-37 AC1: consent declined → nothing stored, no data collected.
 */

import { enrol, fetchPolicy } from "../lib/api";
import { getState, setState } from "../lib/storage";

const statusEl = document.getElementById("status") as HTMLElement;
const enrolForm = document.getElementById("enrol-form") as HTMLElement;
const tokenInput = document.getElementById("token") as HTMLInputElement;
const consentCheckbox = document.getElementById("consent") as HTMLInputElement;
const enrolBtn = document.getElementById("enrol-btn") as HTMLButtonElement;
const pauseBtn = document.getElementById("pause-btn") as HTMLButtonElement;

function renderEnrolledState(paused: boolean) {
  statusEl.textContent = paused
    ? "⏸️ Protection paused"
    : "✅ Enrolled — protection active";
  statusEl.className = paused ? "status not-enrolled" : "status enrolled";
  pauseBtn.textContent = paused ? "Resume Protection" : "Pause Protection";
  pauseBtn.style.display = "block";
  enrolForm.style.display = "none";
}

async function init() {
  const state = await getState();
  if (state.enrolled) {
    renderEnrolledState(state.paused);
  }
}

pauseBtn.addEventListener("click", async () => {
  const state = await getState();
  if (!state.enrolled) return;
  await setState({ paused: !state.paused });
  renderEnrolledState(!state.paused);
});

enrolBtn.addEventListener("click", async () => {
  const token = tokenInput.value.trim();
  const consent = consentCheckbox.checked;

  if (!token) {
    statusEl.textContent = "Enter your enrolment token";
    return;
  }

  // US-37 AC1: consent declined → nothing stored
  if (!consent) {
    statusEl.textContent = "Consent required — nothing was stored";
    statusEl.className = "status not-enrolled";
    return;
  }

  try {
    const instanceId = crypto.randomUUID();
    const result = await enrol(token, instanceId, true, "1.0.0");

    if (result.status === "enrolled") {
      // Store the enrolment token as the extension's API credential — the
      // backend authenticates /browser/verdict, /events and /policy with it
      // (the extension has no web-app JWT). Also store salt + state.
      await chrome.storage.local.set({ access_token: token });
      const policy = await fetchPolicy();
      await setState({
        enrolled: true,
        instanceId: result.instance_id || instanceId,
        salt: policy.salt,
        paused: false,
      });

      renderEnrolledState(false);
    } else {
      statusEl.textContent = result.message;
    }
  } catch (err) {
    statusEl.textContent = "Enrolment failed — check your token";
  }
});

void init();
