import { EDGE, Shape } from "./GraphCanvas";
export function GraphLegend() {
  return <details className="rounded border bg-surface p-2"><summary>Legend</summary>
    <div className="flex flex-wrap gap-3">{(["transaction", "entity", "device", "email", "address", "mule_sink"] as const).map((t) =>
      <span key={t}><svg width="48" height="48" viewBox="-24 -24 48 48" fill="none" stroke="currentColor" aria-hidden><Shape type={t} /></svg>{t}</span>)}</div>
    <div className="flex flex-wrap gap-3">{Object.entries(EDGE).map(([name, [c, dash]]) =>
      <span key={name}><svg width="32" height="8" aria-hidden><line x1="0" x2="32" y1="4" y2="4" stroke={`rgb(var(${c}))`} strokeWidth="2" strokeDasharray={dash} /></svg> {name}</span>)}</div>
    <p>Red outline with ⊘: known fraud. Outer ring: focus.</p>
  </details>;
}
