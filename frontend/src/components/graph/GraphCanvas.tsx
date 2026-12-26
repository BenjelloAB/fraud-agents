"use client";
import { useEffect, useRef, useState } from "react";
export type GraphNode = { id: string; type: "transaction" | "entity" | "device" | "email" | "address" | "mule_sink"; label: string; hop: number; is_known_fraud: boolean; x?: number; y?: number };
export type GraphEdge = { source: string; target: string; type: "USED_DEVICE" | "USES_EMAIL" | "LOCATED_AT" | "PAID_WITH" | "TRANSFER" | "CASH_OUT" | "SHARED_ENTITY"; first_seen?: number; step?: number; amount?: number };
export const EDGE: Record<GraphEdge["type"], [string, string?]> = { USED_DEVICE: ["--s1"], USES_EMAIL: ["--s2"], LOCATED_AT: ["--s8"], PAID_WITH: ["--text-secondary", "1 3"], TRANSFER: ["--s2"], CASH_OUT: ["--s7", "6 3"], SHARED_ENTITY: ["--s4", "8 3 2 3"] };

export function Shape({ type }: { type: GraphNode["type"] }) {
  if (type === "transaction") return <rect x={-8} y={-8} width={16} height={16} rx={3} />;
  if (type === "device") return <polygon points="0,-15 13,-7.5 13,7.5 0,15 -13,7.5 -13,-7.5" />;
  if (type === "email") return <rect x={-18} y={-10} width={36} height={20} rx={10} />;
  if (type === "address") return <polygon points="0,-15 15,0 0,15 -15,0" />;
  return <>{type === "mule_sink" && <circle r={22} />}<circle r={type === "mule_sink" ? 18 : 14} /></>;
}
const COLOR = { transaction: "--text-secondary", entity: "--text-primary", device: "--s1", email: "--s2", address: "--s8", mule_sink: "--s7" };
function layout(nodes: GraphNode[], focusId?: string) {
  return new Map(nodes.map((n) => {
    if (n.x !== undefined && n.y !== undefined) return [n.id, [n.x, n.y]] as const;
    if (n.id === focusId) return [n.id, [380, 210]] as const;
    const ring = nodes.filter((m) => m.hop === n.hop && m.id !== focusId).map((m) => m.id).sort();
    const a = (2 * Math.PI * ring.indexOf(n.id)) / ring.length, r = [110, 110, 170, 220][n.hop] ?? 220;
    return [n.id, [380 + r * Math.cos(a), 210 + r * Math.sin(a)]] as const;
  }));
}
type Props = { nodes: GraphNode[]; edges: GraphEdge[]; preset: "case" | "ieee_ring" | "paysim_chain"; focusId?: string; selectedId?: string | null; onSelect: (id: string | null) => void; scale: number; translate: [number, number]; onView: (s: number, t: [number, number]) => void };
export function GraphCanvas({ nodes, edges, preset, focusId, selectedId, onSelect, scale, translate, onView }: Props) {
  const ref = useRef<SVGSVGElement>(null);
  const [drag, setDrag] = useState<[number, number] | null>(null);
  const pos = layout(nodes, focusId);
  const zoom = (s: number) => onView(Math.min(3, Math.max(0.5, s)), translate);
  useEffect(() => {
    const el = ref.current;
    const wheel = (e: WheelEvent) => { e.preventDefault(); zoom(scale * (e.deltaY < 0 ? 1.1 : 0.9)); };
    el?.addEventListener("wheel", wheel, { passive: false });
    return () => el?.removeEventListener("wheel", wheel);
  });
  const near = new Set(selectedId ? [selectedId, ...edges.flatMap((e) => e.source === selectedId ? [e.target] : e.target === selectedId ? [e.source] : [])] : []);
  return <svg ref={ref} viewBox="0 0 760 420" className="w-full touch-none bg-surface" role="group" aria-label={`Graph neighborhood, ${preset}`} tabIndex={0}
    onKeyDown={(e) => { if (e.key === "+") zoom(scale * 1.2); if (e.key === "-") zoom(scale / 1.2); if (e.key === "0") onView(1, [0, 0]); if (e.key === "Escape") onSelect(null); }}
    onClick={() => onSelect(null)} onPointerDown={(e) => setDrag([e.clientX, e.clientY])} onPointerUp={() => setDrag(null)} onPointerLeave={() => setDrag(null)}
    onPointerMove={(e) => { if (!drag) return; const k = 760 / e.currentTarget.clientWidth; onView(scale, [translate[0] + (e.clientX - drag[0]) * k, translate[1] + (e.clientY - drag[1]) * k]); setDrag([e.clientX, e.clientY]); }}>
    <g transform={`translate(${translate}) scale(${scale})`}>
      {edges.map((e, i) => {
        const a = pos.get(e.source), b = pos.get(e.target); if (!a || !b) return null;
        const [c, dash] = EDGE[e.type], curve = e.type === "SHARED_ENTITY";
        return <path key={i} fill="none" stroke={`rgb(var(${c}))`} strokeWidth={e.type === "CASH_OUT" ? 2.5 : 1.5} strokeDasharray={dash} opacity={selectedId && e.source !== selectedId && e.target !== selectedId ? 0.4 : 1}
          d={curve ? `M${a} Q${(a[0] + b[0]) / 2},${(a[1] + b[1]) / 2 - 28} ${b}` : `M${a} L${b}`} markerEnd={e.type === "TRANSFER" || e.type === "CASH_OUT" ? "url(#arrow)" : undefined}>
          <title>{[e.type, e.step !== undefined && `step ${e.step}`, e.first_seen !== undefined && `first seen ${e.first_seen}`, e.amount !== undefined && `amount ${e.amount}`, curve && "Derived link, not stored in the graph"].filter(Boolean).join(", ")}</title></path>;
      })}
      <defs><marker id="arrow" viewBox="0 0 8 8" refX="22" refY="4" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L8,4 L0,8z" fill="rgb(var(--text-secondary))" /></marker></defs>
      {[...nodes].sort((a, b) => a.hop - b.hop).map((n) => <g key={n.id} transform={`translate(${pos.get(n.id)})`} tabIndex={0} role="button" aria-label={`${n.type} ${n.label}${n.is_known_fraud ? ", known fraud" : ""}`}
        opacity={selectedId && !near.has(n.id) ? 0.4 : n.hop > 1 ? 0.85 : 1} onPointerDown={(e) => e.stopPropagation()} onClick={(e) => { e.stopPropagation(); onSelect(n.id); }} onKeyDown={(e) => { if (e.key === "Enter") onSelect(n.id); }}>
        <g fill={n.id === selectedId ? "rgb(var(--bg-hover))" : "rgb(var(--bg-elevated))"} stroke={`rgb(var(${n.is_known_fraud ? "--block" : COLOR[n.type]}))`} strokeWidth={n.is_known_fraud ? 2.5 : 1.5}><Shape type={n.type} /></g>
        {n.id === focusId && <circle r={20} fill="none" stroke="rgb(var(--ring-focus))" strokeWidth={3} />}
        {n.is_known_fraud && <text x={10} y={-10} fill="rgb(var(--block))">⊘</text>}
        <text y={30} textAnchor="middle" fontSize={11} fill="rgb(var(--text-primary))">{n.label.slice(0, 12)}{n.hop > 1 ? ` h${n.hop}` : ""}</text>
        <title>{`${n.type} ${n.id}, hop ${n.hop}, ${n.is_known_fraud ? "Known fraud as of snapshot" : "Not known fraud"}`}</title>
      </g>)}
    </g>
  </svg>;
}
