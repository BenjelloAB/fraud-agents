import Link from "next/link";
import { ActionChip, CopyButton, StatusChip, UntrustedText } from "@/components/atoms";
import type { ActionName, Decision, Faithfulness } from "@/types/contracts";
import { FaithfulnessPills } from "./FaithfulnessPills";
import { GuardBandIndicator } from "./GuardBandIndicator";
import { Card } from "./parts";
export function DecisionCard({ decision: d, faithfulness, degradedReason, analystNote, evidenceFieldNames, onJumpToField, proposedAction }: { decision: Decision | null; faithfulness?: Faithfulness | null; degradedReason?: string | null; analystNote?: string | null; evidenceFieldNames: ReadonlySet<string>; onJumpToField: (name: string) => void; proposedAction?: ActionName }) {
  return <Card title="Decision" className="lg:col-span-7">{!d ? <p>No decision yet.</p> : <>
    <p className="flex gap-2"><ActionChip action={d.action} size="lg" /><StatusChip status={d.status} /></p>
    <GuardBandIndicator overridden={d.override_flag} reason={d.override_reason} proposedAction={proposedAction} />
    {degradedReason && <p className="text-degraded">{degradedReason}</p>}
    <div className="max-w-[72ch] text-base"><p className="text-xs text-text-muted">Untrusted model output</p><UntrustedText text={d.justification} maxChars={600} /></div>
    <p className="flex flex-wrap gap-1">{d.cited_evidence_fields.map((n) => { const known = evidenceFieldNames.has(n.split(".").pop() ?? n); return <button key={n} type="button" className="btn font-mono" title={known ? undefined : "Not a known evidence field"} onClick={() => onJumpToField(n.split(".").pop() ?? n)}>{!known && "⚠ "}{n}</button>; })}</p>
    {faithfulness && <FaithfulnessPills f={faithfulness} />}
    {d.human_required && <div className="flex flex-wrap items-center gap-2">Human review: {d.human_outcome === "timeout_challenge" ? "Timed out: challenged" : d.human_outcome ?? "pending"}{d.human_outcome === "rejected" && <><StatusChip status="human_override" /><ActionChip action={d.action} /></>}{analystNote && <UntrustedText text={analystNote} />}</div>}
    <p className="font-mono text-text-muted">prompt {d.prompt_version}, plan {d.plan_id ?? "—"}, trace {d.trace_id ?? "—"}{d.trace_id && <><CopyButton text={d.trace_id} label="trace id" /><Link className="btn" href={`/traces?trace_id=${encodeURIComponent(d.trace_id)}`}>View trace</Link></>}</p>
  </>}</Card>;
}
