import type { Plan, ToolName } from "@/types/contracts";
const NODE: Record<ToolName, string> = { behavior_analyst: "node_behavior", graph_detector: "node_graph", risk_evaluator: "node_risk", retrieve_similar_cases: "node_memory", arbiter_decide: "node_decide" };
export function RoutingPath({ path, plan, degraded, onNodeClick }: { path: string[]; plan?: Plan | null; degraded?: boolean; onNodeClick: (node: string) => void }) {
  const planned = plan?.plan.map((s) => NODE[s.tool]) ?? [];
  const visited = path.length ? path : planned;
  const count = new Map<string, number>();
  visited.forEach((n) => count.set(n, (count.get(n) ?? 0) + 1));
  const skipped = path.length ? planned.filter((n) => !count.has(n)) : [];
  const chip = (n: string, label: string, extra: string) => <button key={n + label} type="button" className={`btn ${extra}`} onClick={() => onNodeClick(n)}>{label}</button>;
  return <div className="space-y-2">
    {!path.length && <p>Derived from the plan; no routing path recorded.</p>}
    <div className="flex flex-wrap gap-1">{Array.from(count, ([n, c]) => chip(n, `${n.replace("node_", "")}${c > 1 ? ` ×${c}` : ""}`, n === "arbiter_router" ? "rounded-full" : n === "node_failsafe" ? "text-degraded" : n === "node_human_interrupt" ? "text-pending" : ""))}
      {skipped.map((n) => chip(n, `${n.replace("node_", "")} skipped`, "border-dashed opacity-60"))}</div>
    {degraded && <p className="text-degraded">Degraded run</p>}
    <p className="text-text-muted">The supervisor routes one step at a time. The linear chain (ablation A3) would run all steps in a fixed order.</p>
  </div>;
}
