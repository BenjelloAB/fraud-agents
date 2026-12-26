type Key = "event_type" | "node" | "agent";
export type TraceFilterValue = Record<Key, string[]> & { guardrailOnly: boolean; q: string };
export function TraceFilters({ value, onChange, options }: { value: TraceFilterValue; onChange: (v: TraceFilterValue) => void; options: Record<Key, string[]> }) {
  return (
    <div className="flex flex-wrap items-start gap-3">
      {(["event_type", "node", "agent"] as const).map((k) => (
        <details key={k} className="relative"><summary className="btn">{k}{value[k].length > 0 && ` (${value[k].length})`}</summary>
          <div className="absolute z-20 max-h-72 w-60 overflow-auto rounded border bg-elevated p-2 shadow-pop">
            {options[k].map((o) => <label key={o} className="block"><input type="checkbox" checked={value[k].includes(o)} onChange={(e) => onChange({ ...value, [k]: e.target.checked ? [...value[k], o] : value[k].filter((x) => x !== o) })} /> {o}</label>)}
          </div>
        </details>))}
      <label><input type="checkbox" checked={value.guardrailOnly} onChange={(e) => onChange({ ...value, guardrailOnly: e.target.checked })} /> Guardrail trips only</label>
      <input className="rounded border bg-surface px-2 py-1" aria-label="Search payload_ref" placeholder="Search payload_ref" value={value.q} onChange={(e) => onChange({ ...value, q: e.target.value })} />
    </div>
  );
}
