/**
 * OrgVisibilityPage — N-2 transparency (direction rule).
 *
 * "What my organisation can see": lists exactly which data classes are visible
 * to the organisation, to which roles, and since when. Personal-context data
 * is never listed as org-visible (it is personal scope). This is the member's
 * transparency view required by N-2.
 *
 * Route: /my/visibility
 */

import { useEffect, useState } from "react";
import { api } from "../../lib/api";

interface DataClass {
  class: string;
  visible_to: string;
  since: string;
}
interface OrgVisibility {
  policy_version: string;
  data_classes: DataClass[];
}

export default function OrgVisibilityPage() {
  const [data, setData] = useState<OrgVisibility | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void (async () => {
      try {
        const r = await api.get<OrgVisibility>("/identity/org-visibility");
        setData(r.data);
      } catch (e) {
        setErr(e instanceof Error ? e.message : "Could not load your visibility policy");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading) return <div className="p-6 text-[var(--muted-foreground)]">Loading…</div>;
  if (err)
    return (
      <div className="p-6" role="alert">
        <p className="text-error">{err}</p>
      </div>
    );
  if (!data) return null;

  return (
    <div className="mx-auto max-w-3xl p-6">
      <h1 className="text-2xl font-semibold text-navy">What my organisation can see</h1>
      <p className="mt-1 text-sm text-[var(--muted-foreground)]">
        Transparency (N-2): exactly which data classes your organisation can see, which roles can
        see them, and since when. Your personal submissions are never visible to your organisation
        unless you explicitly share a specific item.
      </p>
      <p className="mt-2 text-xs text-[var(--muted-foreground)]">
        Policy version: {data.policy_version}
      </p>

      <div className="mt-4 overflow-hidden rounded-card border border-border">
        <table className="w-full text-left text-sm">
          <thead className="bg-canvas text-xs uppercase tracking-wide text-[var(--muted-foreground)]">
            <tr>
              <th className="px-4 py-2">Data class</th>
              <th className="px-4 py-2">Visible to</th>
              <th className="px-4 py-2">Since</th>
            </tr>
          </thead>
          <tbody>
            {data.data_classes.map((dc, i) => (
              <tr key={i} className="border-t border-border">
                <td className="px-4 py-3 font-medium text-foreground">{dc.class}</td>
                <td className="px-4 py-3 text-[var(--muted-foreground)]">{dc.visible_to}</td>
                <td className="px-4 py-3 text-[var(--muted-foreground)]">{dc.since}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-4 rounded-card border border-border bg-card p-4 text-sm text-[var(--muted-foreground)]">
        <p className="font-medium text-navy">Your personal data</p>
        <p className="mt-1">
          Anything you submit in a personal context — resilience cases, incidents, toolkit results,
          assistant chats, personal assessments — belongs to you. Your organisation, managers and
          admins cannot see it. The only way an organisation sees a personal item is if you
          explicitly share that specific item (a revocable share grant).
        </p>
      </div>
    </div>
  );
}