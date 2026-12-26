"use client";
import { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartFrame } from "@/components/charts";
import { prob } from "@/lib/format";

export const SYSTEMS = ["frozen", "memory_only", "memory_plus_retrain"] as const;
export type System = (typeof SYSTEMS)[number];
export type Metric = "recall_at_90_precision" | "recall_at_T0_threshold";
type Point = { T0: number | null; T1: number | null; T2: number | null; time_to_detect: number | null };
const BLOCKS = [["T0", "Before drift"], ["T1", "Early drift"], ["T2", "Late drift"]] as const;
// UI_SPEC 1.5, series s1-s3 (theme variables)
const STYLE = {
  frozen: { color: "rgb(var(--s1))", shape: "circle" },
  memory_only: { color: "rgb(var(--s2))", shape: "square" },
  memory_plus_retrain: { color: "rgb(var(--s3))", shape: "triangle" },
} as const;
const MARK = { circle: "●", square: "■", triangle: "▲" };

export function DriftChart({ systems, metric }: { systems: Record<System, Point>; metric: Metric; unit: "seconds" | "steps" }) {
  const [only, setOnly] = useState<System | null>(null);
  const label = metric === "recall_at_90_precision" ? "Recall at 90% precision" : "Recall at the T0 threshold";
  const data = BLOCKS.map(([k, name]) => ({ name, ...Object.fromEntries(SYSTEMS.map((s) => [s, systems[s][k]])) }));
  const summary = SYSTEMS.map((s) => `${s}: ${BLOCKS.map(([k]) => prob(systems[s][k])).join(", ")}`).join("; ");
  return (
    <ChartFrame title={`${label}, before and after drift onset`} reading="Select a system to isolate it." ariaLabel={`${label}. ${summary}`} source="reports/ablations/a4_drift_memory.json"
      table={<table className="w-full tabular-nums"><thead><tr><th>System</th>{BLOCKS.map(([k, n]) => <th key={k}>{n}</th>)}</tr></thead><tbody>{SYSTEMS.map((s) => <tr key={s}><th>{s}</th>{BLOCKS.map(([k]) => <td key={k}>{prob(systems[s][k])}</td>)}</tr>)}</tbody></table>}>
      <div className="flex flex-wrap gap-3">
        {SYSTEMS.map((s) => (
          <button type="button" key={s} aria-pressed={only === s} onClick={() => setOnly(only === s ? null : s)}>
            <span style={{ color: STYLE[s].color }}>{MARK[STYLE[s].shape]}</span> {s}
          </button>
        ))}
      </div>
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={data} accessibilityLayer>
              <CartesianGrid vertical={false} strokeOpacity={0.2} />
              <XAxis dataKey="name" />
              <YAxis domain={[0, 1]} />
              <Tooltip formatter={(v) => prob(Number(v))} />
              <ReferenceArea x1="Early drift" x2="Late drift" fillOpacity={0.12} label="After drift onset" />
              {SYSTEMS.filter((s) => !only || only === s).map((s) => (
                <Line key={s} dataKey={s} stroke={STYLE[s].color} strokeWidth={2.5} connectNulls={false}
                  legendType={STYLE[s].shape} dot={{ r: 4, fill: STYLE[s].color }} />
              ))}
            </LineChart>
          </ResponsiveContainer>
    </ChartFrame>
  );
}
