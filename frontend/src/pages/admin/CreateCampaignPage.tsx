/**
 * Create campaign wizard (W-07).
 *
 * Multi-step wizard: details → targets → template → review → launch.
 * Spec §2 rule 3: mandatory authorisation checkbox before launch.
 */

import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import api from "../../lib/api";

interface Template {
  id: string;
  name: string;
  scenario_type: string;
  subject: string;
  approval_status: string;
  difficulty: number;
  llm_generated: boolean;
}

interface Employee {
  id: string;
  name: string;
  email: string;
  department_id: string | null;
  consent_status: string;
}

interface Department {
  id: string;
  name: string;
}

export default function CreateCampaignPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);

  // Form state
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [selectedEmployees, setSelectedEmployees] = useState<Set<string>>(new Set());
  const [consentConfirmed, setConsentConfirmed] = useState(false);

  // UI state
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [campaignId, setCampaignId] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const [t, e, d] = await Promise.all([
          api.get<Template[]>("/campaigns/templates", { params: { approval_status: "approved" } }),
          api.get<Employee[]>("/admin/employees"),
          api.get<Department[]>("/admin/departments"),
        ]);
        setTemplates(t.data.filter((t) => t.approval_status === "approved"));
        setEmployees(e.data);
        setDepartments(d.data);
      } catch {
        setError("Could not load form data. Please try again.");
      } finally {
        setLoading(false);
      }
    }
    void load();
  }, []);

  function toggleEmployee(id: string) {
    setSelectedEmployees((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  async function handleNext() {
    setError(null);
    setSubmitting(true);

    try {
      if (step === 1) {
        if (campaignId) {
          // Campaign already created on a previous pass through step 1.
          setStep(2);
          return;
        }
        // Create campaign
        const response = await api.post<{ id: string }>("/campaigns", {
          name,
          description: description || null,
          department_id: departmentId || null,
          template_id: templateId,
        });
        setCampaignId(response.data.id);
        setStep(2);
      } else if (step === 2) {
        // Add targets
        await api.post(`/campaigns/${campaignId}/targets`, {
          employee_ids: Array.from(selectedEmployees),
        });
        setStep(3);
      } else if (step === 3 && campaignId) {
        // Submit for approval (UC-16): launch itself happens on the campaign
        // detail page after a department manager approves it and an
        // administrator ticks the authorisation checkbox.
        navigate(`/admin/campaigns/${campaignId}`);
      }
    } catch (err) {
      const detail =
        (err as { response?: { data?: { detail?: string } } }).response?.data?.detail ||
        "Something went wrong. Please try again.";
      setError(detail);
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12">
        <span className="material-symbols-outlined animate-spin text-navy">progress_activity</span>
      </div>
    );
  }

  // When a department is selected, only its employees are eligible targets.
  const eligibleEmployees = employees.filter(
    (e) =>
      e.consent_status === "granted" &&
      (!departmentId || e.department_id === departmentId)
  );

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold text-navy">Create campaign</h1>
        <p className="mt-1 text-sm text-on-surface-variant">
          Step {step} of 3 — {["Details", "Targets", "Review & submit"][step - 1]}
        </p>
      </div>

      {/* Progress bar */}
      <div className="flex gap-2">
        {[1, 2, 3].map((s) => (
          <div
            key={s}
            className={`h-1.5 flex-1 rounded-full ${
              s <= step ? "bg-navy" : "bg-border"
            }`}
          />
        ))}
      </div>

      {error && (
        <div className="rounded-card border border-error-container bg-error-container p-4 text-sm text-on-error-container">
          {error}
        </div>
      )}

      {/* Step 1: Details */}
      {step === 1 && (
        <div className="space-y-4 rounded-card border border-border bg-surface p-6">
          <div>
            <label className="mb-1.5 block text-sm font-medium text-on-surface">
              Campaign name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Q1 Password Awareness"
              className="w-full rounded-card border border-border px-3 py-2.5 text-sm focus:border-navy focus:outline-none focus:ring-1 focus:ring-navy"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-sm font-medium text-on-surface">
              Description (optional)
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Test awareness of password phishing attempts"
              rows={3}
              className="w-full rounded-card border border-border px-3 py-2.5 text-sm focus:border-navy focus:outline-none focus:ring-1 focus:ring-navy"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-sm font-medium text-on-surface">
              Department
            </label>
            <select
              value={departmentId}
              onChange={(e) => {
                setDepartmentId(e.target.value);
                setSelectedEmployees(new Set());
              }}
              className="w-full rounded-card border border-border px-3 py-2.5 text-sm focus:border-navy focus:outline-none focus:ring-1 focus:ring-navy"
            >
              <option value="" disabled>
                Select a department
              </option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-sm font-medium text-on-surface">
              Phishing template
            </label>
            {templates.length === 0 ? (
              <p className="text-sm text-on-surface-variant">
                No approved templates available. Create and approve a template first.
              </p>
            ) : (
              <div className="space-y-2">
                {templates.map((t) => (
                  <label
                    key={t.id}
                    className={`flex cursor-pointer items-start gap-3 rounded-card border p-3 transition-colors ${
                      templateId === t.id
                        ? "border-navy bg-primary-container"
                        : "border-border hover:bg-canvas"
                    }`}
                  >
                    <input
                      type="radio"
                      name="template"
                      checked={templateId === t.id}
                      onChange={() => setTemplateId(t.id)}
                      className="mt-0.5"
                    />
                    <div>
                      <div className="font-medium text-on-surface">{t.name}</div>
                      <div className="text-sm text-on-surface-variant">
                        {t.scenario_type.replace(/_/g, " ")} · Difficulty {t.difficulty}/5
                        {t.llm_generated && " · AI generated"}
                      </div>
                    </div>
                  </label>
                ))}
              </div>
            )}
          </div>

          <div className="flex justify-end pt-2">
            <button
              onClick={handleNext}
              disabled={!name || !departmentId || !templateId || submitting}
              className="rounded-card bg-navy px-5 py-2.5 text-sm font-medium text-white hover:bg-navy-light disabled:opacity-50"
            >
              {submitting ? "Creating…" : "Next: choose targets"}
            </button>
          </div>
        </div>
      )}

      {/* Step 2: Targets */}
      {step === 2 && (
        <div className="space-y-4 rounded-card border border-border bg-surface p-6">
          <div>
            <h2 className="font-medium text-on-surface">Select targets</h2>
            <p className="mt-1 text-sm text-on-surface-variant">
              Only employees with granted consent are eligible.{" "}
              {selectedEmployees.size} selected.
            </p>
          </div>

          {eligibleEmployees.length === 0 ? (
            <p className="text-sm text-on-surface-variant">
              No eligible employees. Employees must have consent granted first.
            </p>
          ) : (
            <div className="max-h-80 space-y-2 overflow-y-auto">
              {eligibleEmployees.map((e) => (
                <label
                  key={e.id}
                  className="flex cursor-pointer items-center gap-3 rounded-card border border-border p-3 hover:bg-canvas"
                >
                  <input
                    type="checkbox"
                    checked={selectedEmployees.has(e.id)}
                    onChange={() => toggleEmployee(e.id)}
                  />
                  <div>
                    <div className="font-medium text-on-surface">{e.name}</div>
                    <div className="text-sm text-on-surface-variant">{e.email}</div>
                  </div>
                </label>
              ))}
            </div>
          )}

          <div className="flex justify-between pt-2">
            <button
              onClick={() => setStep(1)}
              className="rounded-card border border-border px-5 py-2.5 text-sm font-medium text-on-surface-variant hover:bg-canvas"
            >
              Back
            </button>
            <button
              onClick={handleNext}
              disabled={selectedEmployees.size === 0 || submitting}
              className="rounded-card bg-navy px-5 py-2.5 text-sm font-medium text-white hover:bg-navy-light disabled:opacity-50"
            >
              {submitting ? "Adding…" : "Next: review & submit"}
            </button>
          </div>
        </div>
      )}

      {/* Step 3: Review & submit for approval */}
      {step === 3 && (
        <div className="space-y-4 rounded-card border border-border bg-surface p-6">
          <div>
            <h2 className="font-medium text-on-surface">Review & submit</h2>
            <p className="mt-1 text-sm text-on-surface-variant">
              Campaign: <strong>{name}</strong> · {selectedEmployees.size} targets ·{" "}
              {departments.find((d) => d.id === departmentId)?.name ?? "All departments"}
            </p>
          </div>

          <div className="rounded-card border border-sky-200 bg-sky-50 p-4 text-sm text-sky-900">
            <div className="font-medium">Approval workflow</div>
            <p className="mt-1">
              A manager for the selected department reviews and approves this campaign
              (approvers cannot approve their own campaigns). After approval, a company
              administrator authorises and launches it from the campaign page.
            </p>
          </div>

          {/* Consent confirmation (spec §2 rule 3) */}
          <div className="rounded-card border border-tertiary-container bg-tertiary-container p-4">
            <label className="flex cursor-pointer items-start gap-3">
              <input
                type="checkbox"
                checked={consentConfirmed}
                onChange={(e) => setConsentConfirmed(e.target.checked)}
                className="mt-0.5"
              />
              <div>
                <div className="font-medium text-tertiary">Target confirmation</div>
                <div className="mt-1 text-sm text-on-surface-variant">
                  I confirm that all selected employees have recorded consent for simulated
                  phishing emails, and this campaign is authorised by the organisation.
                </div>
              </div>
            </label>
          </div>

          <div className="flex justify-between pt-2">
            <button
              onClick={() => setStep(2)}
              className="rounded-card border border-border px-5 py-2.5 text-sm font-medium text-on-surface-variant hover:bg-canvas"
            >
              Back
            </button>
            <button
              onClick={handleNext}
              disabled={!consentConfirmed || submitting}
              className="rounded-card bg-navy px-5 py-2.5 text-sm font-medium text-white hover:bg-navy-light disabled:opacity-50"
            >
              {submitting ? "Submitting…" : "Submit for approval"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}