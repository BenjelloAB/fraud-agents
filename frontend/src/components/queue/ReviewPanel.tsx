"use client";
import Link from "next/link";
import { useState } from "react";
import { ActionChip, CopyButton, StatusChip, UntrustedText } from "@/components/atoms";
import { CostBars } from "@/components/charts";
import { useHotkeys } from "@/hooks/useHotkeys";
import { eventTime, fixed, prob } from "@/lib/format";
import type { CaseDetail, PendingReview, ResumeRequest } from "@/types/contracts";

export type Review = Pick<ResumeRequest, "final_action"> & { outcome: "approved" | "rejected"; analyst_note?: string };

export function ReviewPanel({ item, onSubmit, submitting, detail, disabledReason }: { item: PendingReview; onSubmit: (r: Review) => Promise<void>; submitting: boolean; detail?: CaseDetail; disabledReason?: string }) {
  const [outcome, setOutcome] = useState<Review["outcome"] | null>(null);
  const [final, setFinal] = useState<"CHALLENGE" | "APPROVE">("CHALLENGE");
  const [note, setNote] = useState("");
  const blocked = !outcome || submitting || !!disabledReason;
  const submit = () => { if (!blocked) void onSubmit({ outcome, analyst_note: note || undefined, final_action: outcome === "rejected" ? final : undefined }); };
  useHotkeys({ approve: () => setOutcome("approved"), reject: () => setOutcome("rejected"), submit });
  const r = item.risk, g = detail?.graph_evidence, b = detail?.behavior_evidence;
  return (
    <section className="min-w-0 space-y-3 rounded-lg border bg-surface p-4">
      <h2 className="flex flex-wrap items-center gap-2 font-mono">{item.case_id}<CopyButton text={item.case_id} label="case id" /><StatusChip status="pending_human" /></h2>
      {detail && <p>Event time: {eventTime(detail.dataset, detail.event_time)}</p>}
      <p className="flex items-center gap-2">Proposed action: <ActionChip action={item.proposed_action} /></p>
      {r ? <><CostBars compact costs={r.expected_cost_by_action} optimal={r.cost_optimal_action} decision={item.proposed_action} upperBound={detail?.guard_band.upper_bound} dataset={detail?.dataset} />
        <p className="tabular-nums">p_fraud {prob(r.p_fraud)}, mode {r.mode}</p></> : <p>No risk assessment (degraded run)</p>}
      <div>Justification (untrusted model output)<UntrustedText text={item.justification} /></div>
      {(g || b) && <p>Pattern {g?.suspicious_pattern ?? "—"}, velocity_1h {fixed(b?.velocity_1h)}, new_device {b ? (b.new_device ? "Yes" : "No") : "—"}, top SHAP {r?.top_shap_features[0]?.[0] ?? "—"}</p>}
      <fieldset className="space-y-1 border-t pt-2"><legend className="font-semibold">Your decision</legend>
        <label className="block"><input type="radio" name="outcome" checked={outcome === "approved"} onChange={() => setOutcome("approved")} /> Approve proposed action. Keep {item.proposed_action}. Outcome: <code>approved</code>.</label>
        <label className="block"><input type="radio" name="outcome" checked={outcome === "rejected"} onChange={() => setOutcome("rejected")} /> Reject proposed action. Overturn the system and choose what happens instead. Outcome: <code>rejected</code>.</label>
        {outcome === "rejected" && <div className="flex gap-4 pl-6">Final action: {(["CHALLENGE", "APPROVE"] as const).map((a) => <label key={a}><input type="radio" name="final" checked={final === a} onChange={() => setFinal(a)} /> {a}</label>)}</div>}
      </fieldset>
      <label className="block">Note (optional)<textarea className="block w-full rounded border bg-surface p-2" maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} /><span className="tabular-nums text-text-muted">{note.length} / 200</span></label>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="btn" disabled={blocked} onClick={submit}>{submitting ? "Submitting…" : "Submit decision"}</button>
        <Link className="btn" href={`/cases/${encodeURIComponent(item.case_id)}`}>Open full case</Link>
        {disabledReason && <span className="text-block">{disabledReason}</span>}
      </div>
    </section>
  );
}
