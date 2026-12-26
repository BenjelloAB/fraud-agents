"use client";
import { Bot, Circle, LifeBuoy, Play, ShieldBan, ShieldCheck, UserRoundCheck, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { latency, tokens, truncate } from "@/lib/format";
import type { TraceEvent } from "@/types/contracts";

const MARK: Record<string, [LucideIcon, string]> = { llm_call: [Bot, "text-fake"], validation: [ShieldCheck, "text-approve"], guardrail_trip: [ShieldBan, "text-guardrail"], fallback: [LifeBuoy, "text-degraded"], interrupt: [UserRoundCheck, "text-pending"], resume: [Play, "text-pending"] };
const at = (e: TraceEvent) => typeof e.timestamp === "number" ? e.timestamp * 1000 : e.timestamp ? Date.parse(e.timestamp) : NaN;

export function TraceTimeline({ events, selectedIndex, onSelect, live }: { events: TraceEvent[]; selectedIndex?: number; onSelect: (i: number) => void; live?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const [top, setTop] = useState(0);
  const virtual = events.length > 500;
  const h = typeof document !== "undefined" && document.documentElement.dataset.density === "projector" ? 40 : 36;
  const from = virtual ? Math.max(0, Math.floor(top / h) - 10) : 0;
  const to = virtual ? Math.min(events.length, from + 40) : events.length;
  useEffect(() => {
    const el = box.current;
    if (!el || selectedIndex === undefined) return;
    const y = selectedIndex * h;
    if (y < el.scrollTop) el.scrollTop = y; else if (y + 3 * h > el.scrollTop + el.clientHeight) el.scrollTop = y + 3 * h - el.clientHeight;
  }, [selectedIndex, h]);

  const times = events.map(at), timed = times.every(Number.isFinite);
  const first = timed ? times.reduce((a, b) => Math.min(a, b), Infinity) : 0;
  const starts: number[] = [];
  let total = 0;
  events.forEach((e, i) => { const s = timed ? times[i] - first : total; starts.push(s); total = Math.max(total, s + e.latency_ms); });

  return (
    <>
      {!timed && <p className="text-text-muted">Order shown; start times not recorded</p>}
      <div ref={box} onScroll={(e) => virtual && setTop(e.currentTarget.scrollTop)} className="max-h-[60vh] overflow-auto rounded border bg-surface">
        <table className="w-full whitespace-nowrap text-left tabular-nums">
          <thead className="sticky top-0 bg-surface"><tr>{["#", "node", "event_type", "agent/tool", "tokens in/out", "latency", "payload_ref", "timeline"].map((c) => <th key={c} className="px-2">{c}</th>)}</tr></thead>
          <tbody>
            {from > 0 && <tr style={{ height: from * h }} />}
            {events.slice(from, to).map((e, k) => {
              const i = from + k, [Icon, cls] = MARK[e.event_type] ?? [Circle, "text-text-muted"];
              const failed = !!e.payload_ref?.startsWith("error:");
              return (
                <tr key={i} tabIndex={0} aria-selected={i === selectedIndex} onClick={() => onSelect(i)} onKeyDown={(x) => x.key === "Enter" && onSelect(i)} style={{ height: h }}
                  className={`cursor-pointer border-b hover:bg-hover ${i === selectedIndex ? "bg-hover" : e.event_type === "guardrail_trip" ? "bg-block-tint" : ""}`}>
                  <td className={`px-2 ${failed ? "border-l-4 border-l-block" : ""}`}>{i + 1}</td><td className="px-2">{e.node}</td>
                  <td className="px-2"><span className={`flex items-center gap-1 ${e.event_type === "llm_call" && live ? "text-live" : cls}`}><Icon size={14} aria-hidden />{e.event_type}</span></td>
                  <td className="px-2">{e.agent ?? e.tool ?? "—"}</td>
                  <td className="px-2">{e.event_type === "llm_call" ? `${tokens(e.tokens_in)} / ${tokens(e.tokens_out)}` : "—"}</td>
                  <td className="px-2">{e.latency_ms ? latency(e.latency_ms) : "—"}</td>
                  <td className="px-2 font-mono" title={e.payload_ref ?? undefined}>{e.payload_ref ? truncate(e.payload_ref, 40) : "—"}</td>
                  <td className="w-1/4 min-w-40 px-2"><div className="relative h-3"><div className="absolute h-3 rounded" style={{ left: `${total ? (starts[i] / total) * 99 : 0}%`, width: `${total ? (e.latency_ms / total) * 100 : 0}%`, minWidth: 3, background: "rgb(var(--s1))" }} /></div></td>
                </tr>);
            })}
            {to < events.length && <tr style={{ height: (events.length - to) * h }} />}
          </tbody>
        </table>
      </div>
    </>
  );
}
