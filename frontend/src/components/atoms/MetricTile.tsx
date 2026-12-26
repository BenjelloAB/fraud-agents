"use client";
import { useId, useState } from "react";
import { DASH } from "@/lib/format";

/** `value` should arrive pre-formatted (lib/format). null renders an em dash, never 0. */
export function MetricTile({ label, value, unit, hint, fieldName, emphasis = "none" }: {
  label: string; value: string | number | null; unit?: string; hint?: string; fieldName?: string; emphasis?: "none" | "warn";
}) {
  const [open, setOpen] = useState(false);
  const tip = useId();
  const hasTip = !!(hint || fieldName);
  return (
    <div className={`relative rounded border-l-2 pl-3 ${emphasis === "warn" ? "border-l-hold" : "border-l-border-subtle"}`}>
      <button type="button" disabled={!hasTip} aria-describedby={open ? tip : undefined} className="block w-full text-left"
        onClick={() => setOpen((o) => !o)} onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}>
        <span className="block text-[0.8125rem] font-medium leading-4 text-text-secondary">{label}</span>
        <span className="font-mono text-[1.75rem] font-medium leading-8 tabular-nums">{value ?? DASH}</span>
        {unit && value !== null && <span className="ml-1 text-xs text-text-muted">{unit}</span>}
      </button>
      {open && hasTip && (
        <span id={tip} role="tooltip" className="absolute left-0 top-full z-30 mt-1 w-56 rounded-lg border border-border-default bg-elevated p-2 text-xs shadow-pop">
          {fieldName && <span className="block font-mono">{fieldName}</span>}{hint}
        </span>
      )}
    </div>
  );
}
