import { Database } from "lucide-react";
import { ActionChip, ProvenanceBadge } from "@/components/atoms";
import { amount } from "@/lib/format";
import type { CaseDetail, PendingReview } from "@/types/contracts";

export function QueueList({ items, selectedId, onSelect, details = {} }: { items: PendingReview[]; selectedId?: string; onSelect: (id: string) => void; details?: Record<string, CaseDetail> }) {
  return (
    <ul className="space-y-2">
      {items.map((i) => { const d = details[i.case_id]; return (
        <li key={i.case_id}>
          <button type="button" aria-current={i.case_id === selectedId} onClick={() => onSelect(i.case_id)} className={`w-full space-y-1 rounded-md border p-2 text-left ${i.case_id === selectedId ? "bg-hover" : "bg-surface"}`}>
            <span className="flex items-center gap-2"><span className="truncate font-mono">{i.case_id}</span><ActionChip action={i.proposed_action} /></span>
            <span className="block tabular-nums">exposure {amount(i.expected_exposure)}{d && `, amount ${amount(d.case.amount)}`}</span>
            {d && d.dataset === "paysim" && <span className="flex gap-1"><ProvenanceBadge kind="SYNTHETIC" />{d.tag === "paysim_with_balances" && <ProvenanceBadge kind="LEAK" />}</span>}
            {i.degraded_reason && <span className="block text-degraded">degraded: {i.degraded_reason}</span>}
            <span className="flex items-center gap-1 text-text-muted" title="The paused run is stored in SQLite and survives an API restart."><Database size={12} aria-hidden />Checkpoint saved</span>
          </button>
        </li>); })}
    </ul>
  );
}
