"use client";
import { X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { S } from "@/lib/strings";
import { CopyButton } from "./CopyButton";

function matches(v: unknown, q: string): boolean {
  if (v !== null && typeof v === "object") return Object.entries(v).some(([k, x]) => k.toLowerCase().includes(q) || matches(x, q));
  return String(v).toLowerCase().includes(q);
}
function Node({ name, value, q, depth }: { name?: string; value: unknown; q: string; depth: number }): ReactNode {
  const key = name !== undefined && <span className="text-text-secondary">{name}: </span>;
  if (value !== null && typeof value === "object") {
    const entries = Object.entries(value).filter(([k, x]) => !q || k.toLowerCase().includes(q) || matches(x, q));
    return (
      <details open={depth < 2 || !!q} key={q ? "q" : "all"}>
        <summary className="cursor-pointer">{key}<span className="text-text-muted">{Array.isArray(value) ? `[${value.length}]` : "{…}"}</span></summary>
        <div className="border-l border-border-subtle pl-3">
          {entries.map(([k, x]) => <Node key={k} name={k} value={x} q={q} depth={depth + 1} />)}
        </div>
      </details>
    );
  }
  const color = typeof value === "string" ? "text-approve" : typeof value === "number" ? "text-challenge" : "text-hold";
  return <div className="break-all">{key}<span className={color}>{JSON.stringify(value) ?? "undefined"}</span></div>;
}

export function JsonDrawer({ open, onClose, tabs }: { open: boolean; onClose: () => void; tabs: { id: string; title: string; data: unknown }[] }) {
  const [active, setActive] = useState(tabs[0]?.id);
  const [q, setQ] = useState("");
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const trigger = document.activeElement as HTMLElement | null;
    close.current?.focus();
    return () => trigger?.focus();
  }, [open]);
  if (!open) return null;
  const tab = tabs.find((t) => t.id === active) ?? tabs[0];
  return (
    <aside role="dialog" aria-modal="false" aria-label={S.common.jsonTitle} onKeyDown={(e) => e.key === "Escape" && onClose()}
      className="drawer-in fixed inset-y-0 right-0 z-40 flex w-[480px] max-w-full flex-col border-l bg-elevated shadow-pop max-sm:w-full">
      <div className="flex items-center gap-1 border-b p-2">
        <div role="tablist" className="flex flex-1 gap-1">
          {tabs.map((t) => <button key={t.id} type="button" role="tab" aria-selected={t.id === tab?.id}
            className={`btn border-transparent ${t.id === tab?.id ? "bg-hover" : ""}`} onClick={() => setActive(t.id)}>{t.title}</button>)}
        </div>
        {tab && <CopyButton text={JSON.stringify(tab.data, null, 2)} label={S.common.copyJson} />}
        <button ref={close} type="button" aria-label={S.nav.close} className="btn border-transparent" onClick={onClose}><X size={16} /></button>
      </div>
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={S.common.search} aria-label={S.common.search}
        className="m-2 rounded border border-border-control bg-surface px-2 py-1" />
      <div className="flex-1 overflow-auto p-3 font-mono text-[0.8125rem] leading-[1.125rem]">
        {tab && <Node value={tab.data} q={q.trim().toLowerCase()} depth={0} />}
      </div>
    </aside>
  );
}
