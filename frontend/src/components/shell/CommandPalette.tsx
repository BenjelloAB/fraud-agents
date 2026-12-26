"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ActionChip } from "@/components/atoms/ActionChip";
import { ProvenanceBadge } from "@/components/atoms/ProvenanceBadge";
import { api, ApiError } from "@/lib/api";
import { amount } from "@/lib/format";
import { S } from "@/lib/strings";
import type { CaseSummary } from "@/types/contracts";
import { useModal } from "./KeyHelp";

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useModal(open);
  const router = useRouter();
  const [q, setQ] = useState("");
  const [items, setItems] = useState<CaseSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [index, setIndex] = useState(0);

  useEffect(() => {
    if (!open) { setQ(""); return; }
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      api.cases({ q, limit: 8 }, ctrl.signal)
        .then((p) => { setItems(p.items); setIndex(0); setError(null); })
        .catch((e: unknown) => { if (!ctrl.signal.aborted) setError(e instanceof ApiError ? e.message : String(e)); });
    }, 150);
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [q, open]);

  const go = (c?: CaseSummary) => { if (c) { onClose(); router.push(`/cases/${encodeURIComponent(c.case_id)}`); } };

  return (
    <dialog ref={ref} onClose={onClose} aria-label={S.palette.title} className="mt-24 w-[560px] max-w-[calc(100vw-2rem)]">
      <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={S.palette.placeholder} aria-label={S.palette.title}
        role="combobox" aria-expanded aria-controls="palette-list" aria-activedescendant={items?.[index] ? `pal-${index}` : undefined}
        onKeyDown={(e) => {
          const last = (items?.length ?? 1) - 1;
          if (e.key === "ArrowDown") { e.preventDefault(); setIndex((i) => Math.min(last, i + 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setIndex((i) => Math.max(0, i - 1)); }
          if (e.key === "Enter") { e.preventDefault(); go(items?.[index]); }
        }}
        className="w-full border-b bg-transparent px-4 py-3 font-mono" />
      <ul id="palette-list" role="listbox" className="max-h-80 overflow-auto p-1">
        {error && <li role="alert" className="p-3 text-block">{error}</li>}
        {!error && !items && <li className="p-3 text-text-muted">{S.palette.loading}</li>}
        {!error && items?.length === 0 && <li className="p-3 text-text-muted">{S.palette.empty}</li>}
        {!error && items?.map((c, i) => (
          <li key={c.case_id} id={`pal-${i}`} role="option" aria-selected={i === index} onClick={() => go(c)} onMouseEnter={() => setIndex(i)}
            className={`flex min-h-9 cursor-pointer items-center gap-2 rounded px-3 ${i === index ? "bg-hover" : ""}`}>
            <span className="flex-1 truncate font-mono text-[0.8125rem]">{c.case_id}</span>
            {c.dataset === "paysim" && <ProvenanceBadge kind="SYNTHETIC" />}
            {c.action && <ActionChip action={c.action} />}
            <span className="w-24 text-right font-mono tabular-nums">{amount(c.amount)}</span>
          </li>
        ))}
      </ul>
      <p className="border-t px-4 py-2 text-xs text-text-muted">{S.palette.hint}</p>
    </dialog>
  );
}
