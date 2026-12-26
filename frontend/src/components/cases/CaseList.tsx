"use client";
import { ActionChip, SkeletonBlock, StatusChip } from "@/components/atoms";
import { amount, eventTime } from "@/lib/format";
import { ACTIONS, type CaseQuery, type CaseSummary } from "@/types/contracts";
export type CaseFilters = Pick<CaseQuery, "q" | "action" | "status" | "overridden" | "human_required">;
type Item = Pick<CaseSummary, "case_id" | "amount" | "event_time" | "dataset"> & { action?: CaseSummary["action"]; status?: CaseSummary["status"]; override_flag?: boolean };
export function CaseList({ items, selectedId, onSelect, filters, onFilters, loading }: { items: Item[]; selectedId?: string; onSelect: (id: string) => void; filters: CaseFilters; onFilters: (f: CaseFilters) => void; loading?: boolean }) {
  return <nav aria-label="Cases" className="space-y-2 xl:sticky xl:top-16 xl:max-h-[calc(100vh-8rem)] xl:overflow-auto">
    <input className="w-full rounded border bg-surface px-2 py-1" aria-label="Search case_id" placeholder="Search case_id" value={filters.q ?? ""} onChange={(e) => onFilters({ ...filters, q: e.target.value })} />
    <div className="flex flex-wrap gap-2">
      <select aria-label="action" value={filters.action ?? ""} onChange={(e) => onFilters({ ...filters, action: (e.target.value || undefined) as CaseFilters["action"] })}><option value="">any action</option>{ACTIONS.map((a) => <option key={a}>{a}</option>)}</select>
      <select aria-label="status" value={filters.status ?? ""} onChange={(e) => onFilters({ ...filters, status: (e.target.value || undefined) as CaseFilters["status"] })}><option value="">any status</option>{["ok", "degraded", "pending_human"].map((a) => <option key={a}>{a}</option>)}</select>
      {(["overridden", "human_required"] as const).map((k) => <label key={k}><input type="checkbox" checked={!!filters[k]} onChange={(e) => onFilters({ ...filters, [k]: e.target.checked || undefined })} /> {k}</label>)}
    </div>
    {loading ? <SkeletonBlock height={48} lines={8} /> : items.map((c) => <button key={c.case_id} type="button" aria-current={c.case_id === selectedId} onClick={() => onSelect(c.case_id)} className={`block w-full rounded border p-2 text-left ${c.case_id === selectedId ? "bg-hover" : "bg-surface"}`}>
      <span className="flex flex-wrap items-center gap-2"><span className="truncate font-mono">{c.case_id}</span>{c.action && <ActionChip action={c.action} />}{c.status && <StatusChip status={c.status} />}{c.override_flag && <StatusChip status="overridden" />}</span>
      <span className="text-text-muted tabular-nums">{amount(c.amount)}, {eventTime(c.dataset, c.event_time)}</span></button>)}
  </nav>;
}
