"use client";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import { Bar, BarChart, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { signed, truncate } from "@/lib/format";
import { S } from "@/lib/strings";
import { ChartFrame, useChartStyle } from "./ChartFrame";

type Row = { name: string; value: number };

function Chart({ rows, m, head }: { rows: Row[]; m: number; head: string }) {
  const style = useChartStyle();
  const k = style?.projector ? 1.25 : 1;
  const title = head === S.chart.family ? S.chart.familyTitle : S.chart.shapTitle;
  const top = rows[0];
  const reading = S.chart.shapReading(top.name, top.value >= 0);
  const table = (
    <table className="w-full tabular-nums">
      <thead><tr><th scope="col">{head}</th><th scope="col">{S.chart.value}</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.name}><th scope="row" className="font-mono">{r.name}</th><td className="font-mono">{signed(r.value)}</td></tr>)}</tbody>
    </table>
  );
  const height = (28 * rows.length + 32) * k;
  return (
    <ChartFrame title={title} reading={reading} ariaLabel={`${title}. ${reading}.`} table={table}>
      <div style={{ height }}>
        {style && (
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} layout="vertical" accessibilityLayer margin={{ top: 4, right: 56 * k, bottom: 4, left: 0 }}>
              <XAxis type="number" domain={[-m, m]} padding={{ left: 56 * k }} hide />
              <YAxis type="category" dataKey="name" width={190 * k} axisLine={false} tickLine={false} interval={0}
                tickFormatter={(v: string) => truncate(v, 24)}
                tick={{ fill: style.c["text-muted"], fontSize: 12 * k, fontFamily: "var(--font-mono)" }} />
              <ReferenceLine x={0} stroke={style.c["border-default"]} />
              <Tooltip cursor={false} content={({ active, payload }) => {
                const r = payload?.[0]?.payload as Row | undefined;
                return active && r ? <div className="rounded-lg border border-border-default bg-elevated p-2 font-mono text-xs shadow-pop">{r.name}: {signed(r.value)}</div> : null;
              }} />
              <Bar dataKey="value" barSize={14} isAnimationActive={style.animate} animationDuration={240}>
                {rows.map((r) => <Cell key={r.name} fill={style.c[r.value >= 0 ? "block" : "approve"]} />)}
                <LabelList dataKey="value" content={(p) => {
                  const r = rows[p.index ?? 0];
                  const up = r.value >= 0;
                  const x = Number(p.x), w = Number(p.width);
                  const end = up ? Math.max(x, x + w) : Math.min(x, x + w);
                  const y = Number(p.y) + Number(p.height) / 2;
                  const Icon = up ? ArrowUpRight : ArrowDownRight;
                  const color = style.c[up ? "block" : "approve"];
                  return (<g>
                    <Icon x={up ? end + 2 : end - 14} y={y - 6} size={12} color={color} />
                    <text x={up ? end + 15 : end - 16} y={y + 4} textAnchor={up ? "start" : "end"} fontSize={12 * k} fontFamily="var(--font-mono)" fill={color}>{signed(r.value)}</text>
                  </g>);
                }} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </ChartFrame>
  );
}

export function ShapBars({ features, byFamily, source }: { features: [string, number][]; byFamily?: Record<string, number>; source: "risk" | "behavior" }) {
  const byAbs = (a: Row, b: Row) => Math.abs(b.value) - Math.abs(a.value);
  const rows = features.map(([name, value]) => ({ name, value })).sort(byAbs).slice(0, 5);
  const family = Object.entries(byFamily ?? {}).map(([name, value]) => ({ name, value })).sort(byAbs);
  if (!rows.length) return <p className="text-text-muted">{S.chart.noShap}</p>;
  const m = Math.max(...[...rows, ...family].map((r) => Math.abs(r.value)), 0.001) * 1.15;
  return (
    <div className="flex flex-col gap-4">
      <Chart rows={rows} m={m} head={S.chart.feature} />
      {family.length > 0 && <Chart rows={family} m={m} head={S.chart.family} />}
      <p className="text-xs text-text-muted">{S.chart.positive}{source === "behavior" && <span className="ml-3">{S.chart.behaviorOnly}</span>}</p>
    </div>
  );
}
