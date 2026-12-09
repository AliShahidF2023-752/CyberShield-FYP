/**
 * Dashboard placeholder — M5 shell; real dashboards replace these in M5 Tasks 3-7.
 */

interface Props {
  title: string;
}

export default function DashboardPlaceholder({ title }: Props) {
  return (
    <div className="p-8">
      <h1 className="text-2xl font-bold text-navy mb-4">{title}</h1>
      <div className="bg-surface border border-border rounded-card p-6">
        <p className="text-slate-500">
          Dashboard content arrives in M5 Tasks 3–7. The shell, routing, and
          role-based access are working.
        </p>
      </div>
    </div>
  );
}