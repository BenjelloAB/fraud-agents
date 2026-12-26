import { CopyButton, ProvenanceBadge } from "@/components/atoms";
import { amount, eventTime } from "@/lib/format";
import type { Case, CaseRecord, DatasetTag, LlmMode } from "@/types/contracts";
export function CaseHeader({ record, case: c, tag, llmMode, onOpenJson }: { record: CaseRecord; case: Case; tag: DatasetTag; llmMode: LlmMode; onOpenJson: () => void }) {
  return <header className="space-y-1">
    <div className="flex flex-wrap items-center gap-3">
      <h1 className="font-mono text-base font-semibold">{c.case_id}</h1><CopyButton text={c.case_id} label="case id" />
      <span>{c.dataset === "ieee" ? "IEEE-CIS" : "PaySim"}</span><span className="tabular-nums">amount {amount(c.amount)}</span><span>{eventTime(c.dataset, record.event_time)}</span>
      {llmMode !== "cached" && <ProvenanceBadge kind={llmMode === "live" ? "LIVE_LLM" : "FAKE_LLM"} />}
      {c.dataset === "paysim" && <ProvenanceBadge kind="SYNTHETIC" />}
      {tag === "paysim_with_balances" && <ProvenanceBadge kind="LEAK" title="Balance columns reveal the label. Do not read performance from this view." />}
      <button type="button" className="btn" onClick={onOpenJson}>{"{ } JSON"}</button>
    </div>
    <p className="flex flex-wrap items-center gap-2 font-mono text-text-muted">
      {Object.entries({ transaction_id: c.transaction_id, entity_id: c.entity_id, counterparty_id: c.counterparty_id }).map(([k, v]) => v && <span key={k}>{k} {v}<CopyButton text={v} label={k} /></span>)}
      <span title="Known-fraud labels are used only when label_time <= as_of_time">Graph as of snapshot {record.graph_evidence?.snapshot_id ?? c.snapshot_id ?? "—"}</span>
    </p>
  </header>;
}
