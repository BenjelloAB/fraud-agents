export type Cycle = { t_week: number; status: string; reason?: string };
const ICON: Record<string, string> = { promoted: "↑", rejected: "✕", skipped: "»", initial_champion: "⚑" };

export function RetrainTimeline({ cycles }: { cycles: Cycle[] }) {
  if (!cycles.length) return <p>No retrain cycles in this run.</p>;
  return (
    <ol className="flex gap-3 overflow-x-auto pb-24">
      {cycles.map((c, i) => (
        <li key={`${c.t_week}-${i}`} className="shrink-0">
          <details>
            <summary className="cursor-pointer rounded border px-3 py-1 tabular-nums">
              <span aria-hidden>{ICON[c.status] ?? "?"}</span> t_week {c.t_week}: {c.status}
            </summary>
            <p className="mt-1 max-w-xs">{c.reason || "No reason recorded."}</p>
          </details>
        </li>
      ))}
    </ol>
  );
}
