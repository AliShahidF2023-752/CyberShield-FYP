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

async function init() {
  const state = await getState();
  if (state.enrolled) {
    statusEl.textContent = "✅ Enrolled — protection active";
    statusEl.className = "status enrolled";
    enrolForm.style.display = "none";
  }
}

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
      });

      statusEl.textContent = "✅ Enrolled — protection active";
      statusEl.className = "status enrolled";
      enrolForm.style.display = "none";
    } else {
      statusEl.textContent = result.message;
    }
  } catch (err) {
    statusEl.textContent = "Enrolment failed — check your token";
  }
});

void init();
