"use client";
import { Inbox } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { CopyButton, EmptyState, ErrorBanner, JsonDrawer, SkeletonBlock } from "@/components/atoms";
import { useShell } from "@/components/shell";
import { TraceFilters, type TraceFilterValue } from "@/components/traces/TraceFilters";
import { TraceSummaryTiles } from "@/components/traces/TraceSummaryTiles";
import { TraceTimeline } from "@/components/traces/TraceTimeline";
import { useHotkeys } from "@/hooks/useHotkeys";
import { api } from "@/lib/api";
import { tokens } from "@/lib/format";
import { SUPERVISOR_NODES, type CaseDetail, type TraceEvent } from "@/types/contracts";

const TRIPS: Record<string, string> = { max_llm_calls: "The run used all 5 allowed model calls.", max_tokens: "The run hit the 4 000-token budget.", max_plan_steps: "The plan exceeded its step limit.", max_backtracks: "The supervisor asked to repeat the graph step more than once." };
const uniq = (v: (string | null)[]) => Array.from(new Set(v.filter((x): x is string => !!x))).sort();

export default function TracesPage() {
  const { health, setView } = useShell();
  const [input, setInput] = useState("");
  const [caseId, setCaseId] = useState<string | null>(null);
  const [events, setEvents] = useState<TraceEvent[] | null>(null);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [error, setError] = useState("");
  const [filters, setFilters] = useState<TraceFilterValue>({ event_type: [], node: [], agent: [], guardrailOnly: false, q: "" });
  const [index, setIndex] = useState<number>();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const p = new URLSearchParams(location.search), id = p.get("case_id") ?? p.get("case") ?? "", node = p.get("node");
    setInput(id); setCaseId(id);
    if (node) setFilters((f) => ({ ...f, node: [node] }));
  }, []);
  const load = useCallback(() => {
    if (caseId === null) return () => {};
    let on = true;
    setEvents(null); setDetail(null); setError(""); setIndex(undefined); setOpen(false);
    api.traces({ case_id: caseId }).then((e) => { if (on) setEvents(e); }).catch((e: Error) => { if (on) setError(e.message); });
    if (caseId) api.caseDetail(caseId).then((d) => { if (on) setDetail(d); }).catch(() => {});
    return () => { on = false; };
  }, [caseId]);
  useEffect(() => load(), [load]);
  useEffect(() => { setView({ tag: detail?.tag, llmMode: health?.llm_mode }); return () => setView({}); }, [detail?.tag, health?.llm_mode, setView]);

  const q = filters.q.toLowerCase();
  const shown = (events ?? []).filter((e) => (["event_type", "node", "agent"] as const).every((k) => !filters[k].length || filters[k].includes(e[k] ?? ""))
    && (!filters.guardrailOnly || e.event_type === "guardrail_trip") && (!q || (e.payload_ref ?? "").toLowerCase().includes(q)));
  const event = index === undefined ? undefined : shown[index];
  const move = (d: number) => setIndex((i) => shown.length ? Math.max(0, Math.min(shown.length - 1, i === undefined ? 0 : i + d)) : undefined);
  useHotkeys({ next: () => move(1), prev: () => move(-1), open: () => setOpen(true), escape: () => setOpen(false) });

  function download() {
    const url = URL.createObjectURL(new Blob([shown.map((e) => JSON.stringify(e)).join("\n") + "\n"], { type: "application/x-ndjson" }));
    Object.assign(document.createElement("a"), { href: url, download: `trace-${(caseId || "all").replace(/[^\w-]/g, "_")}.jsonl` }).click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <label>Trace case <input className="rounded border bg-surface px-2 py-1 font-mono" value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && setCaseId(input.trim())} /></label>
        <button type="button" className="btn" onClick={() => setCaseId(input.trim())}>Load</button>
        {uniq(shown.map((e) => e.trace_id)).length === 1 && <span className="font-mono">trace_id {shown[0].trace_id}<CopyButton text={shown[0].trace_id} label="trace id" /></span>}
        <button type="button" className="btn" disabled={!shown.length} onClick={download}>Download .jsonl</button>
      </div>
      {error ? <ErrorBanner title="Couldn't load traces" detail={error} onRetry={() => void load()} />
        : !events ? <SkeletonBlock height={32} lines={6} />
        : !events.length ? <EmptyState icon={<Inbox aria-hidden />} title="No trace events for this case." body="Run it with tracing enabled (TraceLogger(enabled=True))." />
        : <>
          <TraceSummaryTiles events={shown} />
          {detail && <p className="tabular-nums">Case budget: llm_calls {detail.llm_calls} / 5, total_tokens {tokens(detail.total_tokens)} / {tokens(4000)}</p>}
          <TraceFilters value={filters} onChange={(v) => { setFilters(v); setIndex(undefined); setOpen(false); }} options={{ event_type: uniq(events.map((e) => e.event_type)), node: [...SUPERVISOR_NODES], agent: uniq(events.map((e) => e.agent)) }} />
          {event?.event_type === "guardrail_trip" && <p role="status" className="text-guardrail">{TRIPS[event.payload_ref ?? ""] ?? "Guardrail tripped."}</p>}
          <TraceTimeline events={shown} selectedIndex={index} live={health?.llm_mode === "live"} onSelect={(i) => { setIndex(i); setOpen(true); }} />
        </>}
      <JsonDrawer open={open && !!event} onClose={() => setOpen(false)} tabs={[{ id: "event", title: "Event", data: event }]} />
    </div>
  );
}
