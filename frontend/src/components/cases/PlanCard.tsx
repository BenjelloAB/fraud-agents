import { CopyButton, UntrustedText } from "@/components/atoms";
import type { Plan } from "@/types/contracts";
import { Card } from "./parts";
export function PlanCard({ plan, firstTryValid }: { plan: Plan | null; firstTryValid?: boolean }) {
  return <Card title="Plan" className="lg:col-span-7">{!plan ? <p>No plan recorded.</p> : <>
    <p className="font-mono">{plan.plan_id}<CopyButton text={plan.plan_id} label="plan id" /></p>
    {firstTryValid !== undefined && <p className={firstTryValid ? "text-approve" : "text-degraded"}>{firstTryValid ? "✓ Plan valid on first try" : "Plan repaired by fallback"}</p>}
    <ol className="list-decimal space-y-2 pl-5">{plan.plan.map((s) => <li key={s.step}><code>{s.tool}</code><UntrustedText text={s.description} /><details><summary>args</summary><pre className="overflow-x-auto">{JSON.stringify(s.args, null, 2)}</pre></details></li>)}</ol>
  </>}</Card>;
}
