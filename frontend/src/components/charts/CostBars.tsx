"use client";
import { Ban, CircleCheck, CirclePause, Diamond, LockOpen, ShieldQuestion, Star } from "lucide-react";
import { Bar, BarChart, Cell, LabelList, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ActionChip } from "@/components/atoms/ActionChip";
import { StatusChip } from "@/components/atoms/StatusChip";
import { cost, signed } from "@/lib/format";
import { S } from "@/lib/strings";
import { ACTIONS, HUMAN_ACTIONS, type ActionName, type DatasetName } from "@/types/contracts";
import { ChartFrame, useChartStyle } from "./ChartFrame";

const ICONS = { APPROVE: CircleCheck, CHALLENGE: ShieldQuestion, HOLD: CirclePause, BLOCK: Ban };
const TOKEN = { APPROVE: "approve", CHALLENGE: "challenge", HOLD: "hold", BLOCK: "block" } as const;
/** configs/cost_matrix.yaml values as quoted in UI_SPEC 5.1 (formula unconfirmed against guard_band.py). */
const BAND = { ieee: { rel: 0.15, abs: 2 }, paysim: { rel: 0.15, abs: 5 } };

export interface CostBarsProps {
  costs: Record<ActionName, number>; optimal: ActionName; decision?: ActionName; upperBound?: number | null;
  compact?: boolean;
  /** used only to estimate the band when upperBound is absent */
  dataset?: DatasetName;
  /** true (default) shows "Estimated from config": today's API computes upper_bound from the same unverified formula */
  boundEstimated?: boolean;
  margin?: number; humanOverride?: boolean;
}

export function CostBars({ costs, optimal, decision, upperBound, compact, dataset = "ieee", boundEstimated = true, margin, humanOverride }: CostBarsProps) {
  const style = useChartStyle();
  const k = style?.projector ? 1.25 : 1;       // SVG text does not follow the rem root
  const fs = 12 * k;
  const values = ACTIONS.map((a) => costs[a]);
  const best = Math.min(...values);
  const upper = upperBound ?? best + Math.max(BAND[dataset].rel * best, BAND[dataset].abs);
  const estimated = upperBound === undefined || upperBound === null || boundEstimated;
  const inside = (v: number) => v <= upper + 1e-9;
  const second = [...values].sort((a, b) => a - b)[1];
  const max = Math.max(...values, upper) * 1.12;
  const data = ACTIONS.map((action) => ({ action, cost: costs[action] }));
  const aria = S.chart.costAria(optimal, cost(best)) + (decision ? S.chart.decisionAria(decision, inside(costs[decision])) : "");

  const table = (
    <table className="w-full tabular-nums">
      <thead><tr><th scope="col">{S.chart.action}</th><th scope="col">{S.chart.expectedCost}</th><th scope="col">{S.chart.delta}</th><th scope="col">{S.chart.inBand}</th></tr></thead>
      <tbody>{data.map((d) => (
        <tr key={d.action}>
          <th scope="row"><ActionChip action={d.action} marker={d.action === optimal ? "optimal" : undefined} />{d.action === decision && <span className="ml-1 text-xs">{S.chips.decision}</span>}</th>
          <td className="font-mono">{cost(d.cost)}</td><td className="font-mono">{signed(d.cost - best, 2)}</td>
          <td>{inside(d.cost) ? S.chart.yes : S.chart.no}</td>
        </tr>))}</tbody>
    </table>
  );

  return (
    <div>
      {decision && decision !== optimal && <div className="mb-2"><StatusChip status={humanOverride ? "human_override" : "overridden"} /></div>}
      <ChartFrame title={S.chart.expectedCost} reading={S.chart.costReading(optimal)} ariaLabel={aria} table={table}>
        <div style={{ height: (compact ? 142 : 190) * k }}>
          {style && (
            <ResponsiveContainer width="100%" height="100%">
              {/* margin.left stays 0: the 112px gutter is the Y axis itself */}
              <BarChart data={data} layout="vertical" accessibilityLayer barCategoryGap={compact ? 6 : 14}
                margin={{ top: 22, right: costs[optimal] / max > 0.55 ? 150 * k : 64 * k, bottom: compact ? 0 : 8, left: 0 }}>
                <ReferenceArea x1={best} x2={upper} fill={style.c["approve-tint"]} fillOpacity={0.5} stroke="none" />
                <XAxis type="number" domain={[0, max]} tickCount={4} hide={compact} height={36}
                  tickFormatter={(v: number) => cost(v)} stroke={style.c["border-default"]}
                  tick={{ fill: style.c["text-muted"], fontSize: fs, fontFamily: "var(--font-mono)" }}
                  label={{ value: S.chart.costAxis, position: "insideBottom", offset: 0, fill: style.c["text-muted"], fontSize: fs }} />
                <YAxis type="category" dataKey="action" width={112 * k} axisLine={false} tickLine={false}
                  tick={({ x, y, payload }: { x: number; y: number; payload: { value: ActionName } }) => {
                    const Icon = ICONS[payload.value];
                    const color = style.c[TOKEN[payload.value]];
                    return (<g transform={`translate(${x - 104 * k},${y - 8})`}><Icon size={16} color={color} />
                      <text x={22 * k} y={12} fill={color} fontSize={13 * k} fontWeight={500}>{payload.value}</text></g>);
                  }} />
                <ReferenceLine x={upper} stroke={style.c["border-default"]} strokeDasharray="4 4"
                  label={{ value: `${S.chart.guardBand}, ${S.chart.limit(cost(upper))}`, position: "top", fill: style.c["text-muted"], fontSize: fs }} />
                <Tooltip cursor={false} content={({ active, payload }) => {
                  const d = payload?.[0]?.payload as { action: ActionName; cost: number } | undefined;
                  return active && d ? (
                    <div className="rounded-lg border border-border-default bg-elevated p-2 font-mono text-xs tabular-nums shadow-pop">
                      <ActionChip action={d.action} />
                      <div>{S.chart.expectedCost}: {cost(d.cost)}</div><div>{S.chart.delta}: {signed(d.cost - best, 2)}</div>
                      <div>{S.chart.inBand}: {inside(d.cost) ? S.chart.yes : S.chart.no}</div>
                    </div>) : null;
                }} />
                <Bar dataKey="cost" barSize={(compact ? 12 : 22) * k} radius={[0, 4, 4, 0]} isAnimationActive={style.animate} animationDuration={240}>
                  {data.map((d) => <Cell key={d.action} fill={style.c[TOKEN[d.action]]} fillOpacity={0.85}
                    stroke={d.action === optimal ? style.c["text-primary"] : undefined} strokeWidth={d.action === optimal ? 2 : 0} />)}
                  <LabelList dataKey="cost" content={(p) => {
                    const i = p.index ?? 0, a = ACTIONS[i];
                    const end = Number(p.x) + Number(p.width), mid = Number(p.y) + Number(p.height) / 2;
                    const isDec = a === decision, isOpt = a === optimal;
                    const escalates = HUMAN_ACTIONS.includes(a) && !inside(costs[a]);
                    const tx = end + (isDec ? 14 : 6), w = cost(costs[a]).length * 7.5 * k;
                    return (
                      <g fontSize={fs} fontFamily="var(--font-mono)">
                        {isDec && <Diamond x={end - 5} y={mid - 5} size={10} color={style.c["text-primary"]} fill={style.c["text-primary"]} />}
                        <text x={tx} y={compact ? mid + 4 : mid - 1} fill={style.c["text-primary"]}>{cost(costs[a])}</text>
                        {!compact && <text x={tx} y={mid + 12 * k} fill={style.c["text-muted"]}>{signed(costs[a] - best, 2)}{isDec ? ` ${S.chips.decision}` : ""}</text>}
                        {isOpt && <g><Star x={tx + w + 4} y={mid - 11} size={12} color={style.c["text-primary"]} />
                          <text x={tx + w + 19 * k} y={compact ? mid + 4 : mid - 1} fill={style.c["text-primary"]} fontFamily="var(--font-inter)">{S.chips.optimal}</text></g>}
                        {escalates && <g><title>{S.chart.escalation}</title><LockOpen x={tx + w + 4} y={mid - 11} size={12} color={style.c["text-secondary"]} /></g>}
                      </g>);
                  }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </ChartFrame>
      <p className="mt-1 text-xs text-text-muted tabular-nums">{S.chart.margin(cost(margin ?? second - best))}{estimated && <span className="ml-3">{S.chart.estimated}</span>}</p>
    </div>
  );
}
