import { Bars } from "./Bars";
import type { J } from "./parts";
export function A8Chart({ rows }: { rows: J[] }) {
  return <div className="grid gap-4 md:grid-cols-2">{Array.from(new Set(rows.map((r) => r.parameter as string))).map((p) =>
    <Bars key={p} title={p} data={rows.filter((r) => r.parameter === p).map((r) => ({ ...r, name: r.multiplier }))} series={[["observed_actions_cost_per_case", 1], ["reoptimised_rule_cost_per_case", 5]]} />)}</div>;
}
