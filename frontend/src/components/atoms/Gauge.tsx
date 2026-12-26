import { DASH, prob } from "@/lib/format";

export function Gauge({ value, label, max = 1 }: { value: number | null; label: string; max?: number }) {
  const pct = value === null ? 0 : Math.min(100, Math.max(0, (value / max) * 100));
  return (
    <div className="flex items-center gap-3" {...(value === null ? {} : { role: "meter", "aria-label": label, "aria-valuenow": value, "aria-valuemin": 0, "aria-valuemax": max })}>
      <span className="w-32 shrink-0 text-[0.8125rem] font-medium text-text-secondary">{label}</span>
      <span className="h-2 flex-1 overflow-hidden rounded bg-hover"><span className="block h-full bg-s1" style={{ width: `${pct}%` }} /></span>
      <span className="w-14 text-right font-mono text-[0.8125rem] tabular-nums">{value === null ? DASH : prob(value)}</span>
    </div>
  );
}
