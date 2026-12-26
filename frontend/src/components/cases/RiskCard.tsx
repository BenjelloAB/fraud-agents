import { CostBars } from "@/components/charts";
import { cost, prob } from "@/lib/format";
import type { ActionName, DatasetName, RiskAssessment } from "@/types/contracts";
import { Card, Field } from "./parts";
export function RiskCard({ risk: r, decisionAction, guardBand, dataset }: { risk: RiskAssessment | null; decisionAction?: ActionName; guardBand?: { inside: boolean; reason: string; upper_bound?: number | null }; dataset?: DatasetName }) {
  return <Card title="Risk" className="lg:col-span-7">{!r ? <p>No risk assessment (degraded run)</p> : <>
    <div className="grid grid-cols-3 gap-2"><Field name="p_fraud" value={prob(r.p_fraud)} /><Field name="mode" value={r.mode} /><Field name="cost_margin_to_second_best" value={cost(r.cost_margin_to_second_best)} /></div>
    <div id="f-expected_cost_by_action"><CostBars costs={r.expected_cost_by_action} optimal={r.cost_optimal_action} decision={decisionAction} upperBound={guardBand?.upper_bound} dataset={dataset} margin={r.cost_margin_to_second_best} /></div>
    <p className="text-text-muted">model {r.model_version}, cost matrix {r.cost_matrix_version}</p></>}</Card>;
}
