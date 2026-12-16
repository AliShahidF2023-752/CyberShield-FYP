/**
 * ScenariosPage (W-47 Simulation Laboratory list) — N15/N16.
 *
 * Lists the scenario categories (13) and the authored scenarios. Each scenario
 * links into the player (W-48). Everything is a rendered mock inside CyberShield
 * — nothing is sent outside, fictional organisations only (spec 5.3).
 */

import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, apiErrorMessage } from "../../lib/api";

interface ScenarioCategory {
  category: string;
  count: number;
}
interface Scenario {
  id: string;
  category: string;
  channel: string;
  title: string;
  slug: string;
  difficulty: number;
  twin_dimensions?: string[];
}

const CAT_LABELS: Record<string, string> = {
  phishing_emails: "Phishing emails",
  fake_banking_sms: "Fake banking SMS",
  whatsapp_impersonation: "WhatsApp impersonation",
  qr_code_scams: "QR-code scams",
  fake_delivery: "Fake delivery notifications",
  fraudulent_invoice: "Fraudulent invoice requests",
  bec: "Business email compromise",
  fake_job_offers: "Fake job offers",
  social_media_impersonation: "Social media impersonation",
  tech_support_scams: "Technical support scams",
  file_sharing: "Suspicious file-sharing",
  ai_voice_impersonation: "AI voice impersonation",
  deepfake_awareness: "Deepfake awareness",
};

export default function ScenariosPage() {
  const navigate = useNavigate();
  const [categories, setCategories] = useState<ScenarioCategory[]>([]);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [pickingAdaptive, setPickingAdaptive] = useState(false);

  useEffect(() => {
    void (async () => {
      try {
        const [c, s] = await Promise.all([
          api.get<ScenarioCategory[]>("/scenarios/categories"),
          api.get<Scenario[]>("/scenarios"),
        ]);
        setCategories(c.data || []);
        setScenarios(s.data || []);
      } catch (e) {
        setErr(apiErrorMessage(e, "Could not load the Simulation Laboratory"));
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const startAdaptive = async () => {
    setPickingAdaptive(true);
    setErr(null);
    try {
      const r = await api.get<{ slug: string }>("/scenarios/adaptive");
      navigate(`/my/scenarios/${r.data.slug}`);
    } catch (e) {
      setErr(apiErrorMessage(e, "Could not select an adaptive scenario"));
    } finally {
      setPickingAdaptive(false);
    }
  };

  if (loading) return <div className="p-6 text-[var(--muted-foreground)]">Loading…</div>;
  if (err)
    return (
      <div className="p-6" role="alert">
        <p className="text-error">{err}</p>
      </div>
    );

  const filtered = filter
    ? scenarios.filter((s) => s.category === filter)
    : scenarios;

  return (
    <div className="mx-auto max-w-5xl p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-navy">Simulation Laboratory</h1>
          <p className="mt-1 text-sm text-[var(--muted-foreground)]">
            Safe practice scenarios — rendered mocks inside CyberShield, fictional organisations only.
          </p>
        </div>
        <button
          onClick={() => void startAdaptive()}
          disabled={pickingAdaptive || scenarios.length === 0}
          className="rounded-card bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark disabled:opacity-50"
        >
          {pickingAdaptive ? "Picking…" : "Play adaptive next scenario"}
        </button>
      </div>

      {/* Category filter */}
      <div className="mt-4 flex flex-wrap gap-2">
        <button
          onClick={() => setFilter("")}
          className={`rounded px-3 py-1 text-sm ${!filter ? "bg-navy text-white" : "bg-canvas text-[var(--muted-foreground)]"}`}
        >
          All ({scenarios.length})
        </button>
        {categories.map((cat) => (
          <button
            key={cat.category}
            onClick={() => setFilter(cat.category)}
            className={`rounded px-3 py-1 text-sm ${filter === cat.category ? "bg-navy text-white" : "bg-canvas text-[var(--muted-foreground)]"}`}
          >
            {CAT_LABELS[cat.category] ?? cat.category} ({cat.count})
          </button>
        ))}
      </div>

      {/* Scenario list */}
      <div className="mt-4 space-y-2">
        {filtered.map((s) => (
          <div
            key={s.id}
            className="flex items-center justify-between rounded-card border border-border bg-card p-4"
          >
            <div>
              <div className="flex items-center gap-2">
                <span className="font-medium text-navy">{s.title}</span>
                <span className="text-xs text-[var(--muted-foreground)]">
                  difficulty {s.difficulty}/5 · {s.channel}
                </span>
              </div>
              <p className="mt-1 text-xs text-[var(--muted-foreground)]">
                {CAT_LABELS[s.category] ?? s.category}
                {s.twin_dimensions && s.twin_dimensions.length > 0
                  ? ` · targets ${s.twin_dimensions.join(", ")}`
                  : ""}
              </p>
            </div>
            <Link
              to={`/my/scenarios/${s.slug}`}
              className="ml-4 shrink-0 rounded bg-navy px-4 py-2 text-sm font-medium text-white hover:bg-navy-dark"
            >
              Play
            </Link>
          </div>
        ))}
        {filtered.length === 0 && (
          <p className="text-sm text-[var(--muted-foreground)]">No scenarios in this category.</p>
        )}
      </div>
    </div>
  );
}