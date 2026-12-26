import { MetricTile } from "@/components/atoms";
import { latency, tokens } from "@/lib/format";
import type { TraceEvent } from "@/types/contracts";

export function TraceSummaryTiles({ events }: { events: TraceEvent[] }) {
  const sum = (k: "tokens_in" | "tokens_out" | "latency_ms") => events.reduce((t, e) => t + (e[k] ?? 0), 0);
  const count = (t: string) => events.filter((e) => e.event_type === t).length;
  const tiles: [string, string | number][] = [["Events", events.length], ["LLM calls", count("llm_call")], ["Tokens in", tokens(sum("tokens_in"))], ["Tokens out", tokens(sum("tokens_out"))], ["Latency Σ", latency(sum("latency_ms"))], ["Guardrail trips", count("guardrail_trip")], ["Fallbacks", count("fallback")]];
  return <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">{tiles.map(([label, value]) => <MetricTile key={label} label={label} value={value} />)}</div>;
}
