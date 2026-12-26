import { ProvenanceBadge } from "@/components/atoms/ProvenanceBadge";
import { S } from "@/lib/strings";
import type { DatasetTag } from "@/types/contracts";

const TAGS: DatasetTag[] = ["ieee", "paysim_without_balances", "paysim_with_balances"];

export function DatasetSwitcher({ value, onChange }: { value: DatasetTag; onChange: (t: DatasetTag) => void }) {
  return (
    <div role="radiogroup" aria-label={S.dataset.label} className="flex flex-wrap items-center gap-1 rounded-md border border-border-control p-0.5">
      {TAGS.map((t) => (
        <button key={t} type="button" role="radio" aria-checked={t === value} onClick={() => onChange(t)}
          className={`min-h-9 rounded px-2 text-[0.8125rem] font-medium ${t === value ? "bg-hover text-text-primary" : "text-text-secondary"}`}>
          {S.dataset[t]}
        </button>
      ))}
      {value !== "ieee" && <ProvenanceBadge kind="SYNTHETIC" />}
      {value === "paysim_with_balances" && <ProvenanceBadge kind="LEAK" />}
    </div>
  );
}
