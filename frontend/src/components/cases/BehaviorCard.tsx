import { Gauge, SealedLabel } from "@/components/atoms";
import { ShapBars } from "@/components/charts";
import { fixed, signed } from "@/lib/format";
import type { BehaviorEvidence, ToolError } from "@/types/contracts";
import { Card, Failure, Field, yes } from "./parts";
export function BehaviorCard({ evidence: e, toolError }: { evidence: BehaviorEvidence | null; toolError?: ToolError }) {
  return <Card title="Behavior evidence" className="lg:col-span-6"><SealedLabel /><Failure e={toolError} />{!e ? <p>Behavior evidence not collected for this case</p> : <>
    <div className="grid grid-cols-3 gap-2">{(["velocity_1h", "velocity_24h", "velocity_7d"] as const).map((k) => <Field key={k} name={k} value={e[k]} />)}
      <Field name="amount_zscore" value={signed(e.amount_zscore)} /><Field name="amount_ratio_to_max" value={fixed(e.amount_ratio_to_max, 3)} /><Field name="time_since_last_tx" value={fixed(e.time_since_last_tx)} />
      {(["has_history", "new_device", "new_email", "new_address", "unusual_hour"] as const).map((k) => <Field key={k} name={k} value={yes(e[k])} />)}</div>
    {(["anomaly_score", "behavior_prob"] as const).map((k) => <div key={k} id={`f-${k}`}>{k}<Gauge value={e[k]} label={k} /></div>)}
    <div id="f-top_shap_features"><ShapBars features={e.top_shap_features} source="behavior" /></div>
    <p id="f-data_quality_flags">{e.data_quality_flags.join(", ")}</p><p className="text-text-muted">as_of_time {e.as_of_time}</p>
  </>}</Card>;
}
