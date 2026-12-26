/** UI_SPEC 4.0 and 0.3 rule 6. Pair every numeric output with the `tabular-nums` class. */
import type { DatasetName } from "@/types/contracts";

export const DASH = "—";
const MINUS = "−";
const THIN = "\u2009";
type N = number | null | undefined;
const missing = (v: N): v is null | undefined => v === null || v === undefined || !Number.isFinite(v);
const minus = (s: string) => s.replace(/^-/, MINUS);

export function fixed(v: N, digits = 0, group = true): string {
  if (missing(v)) return DASH;
  return minus(v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: group }));
}
export const prob = (v: N) => fixed(v, 3, false);
export const cost = (v: N) => fixed(v, 2);
export const amount = (v: N) => fixed(v, 2);
export const tokens = (v: N) => (missing(v) ? DASH : fixed(Math.round(v)).replace(/,/g, THIN));
export const signed = (v: N, digits = 3) => (missing(v) ? DASH : `${v > 0 ? "+" : ""}${fixed(v, digits)}`);
export const sig4 = (v: N) => (missing(v) ? DASH : minus(v.toPrecision(4)));
export const percent = (v: N, digits = 0) => (missing(v) ? DASH : `${fixed(v * 100, digits)}%`);
export function latency(ms: N): string {
  if (missing(ms)) return DASH;
  return ms < 1000 ? `${Math.round(ms)} ms` : `${fixed(ms / 1000, 2)} s`;
}
const pad = (h: number) => String(h).padStart(2, "0");
/** No calendar dates anywhere: IEEE is relative seconds, PaySim is a step (hour). */
export function eventTime(dataset: DatasetName, t: N): string {
  if (missing(t)) return DASH;
  if (dataset === "ieee") return `day ${Math.floor(t / 86400)}, ${pad(Math.floor(t / 3600) % 24)}h`;
  return `step ${t} (day ${Math.floor(t / 24)}, ${pad(t % 24)}h)`;
}
export function duration(dataset: DatasetName, v: N): string {
  if (missing(v)) return DASH;
  if (dataset === "paysim") return `${fixed(v)} ${v === 1 ? "step" : "steps"}`;
  if (v < 60) return `${Math.round(v)} s`;
  if (v < 3600) return `${Math.floor(v / 60)} min`;
  if (v < 86400) return `${Math.floor(v / 3600)} h ${Math.floor((v % 3600) / 60)} min`;
  return `${Math.floor(v / 86400)} d ${Math.floor((v % 86400) / 3600)} h`;
}
export const hops = (v: N) => (missing(v) ? "none within 3 hops" : String(v));
export const truncate = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);
