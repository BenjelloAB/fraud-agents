"use client";
import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { S } from "@/lib/strings";
import { useToast } from "./Toaster";

export function CopyButton({ text, label }: { text: string; label: string }) {
  const [done, setDone] = useState(false);
  const [manual, setManual] = useState(false);
  const { toast } = useToast();
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true); setTimeout(() => setDone(false), 1200);
      toast({ kind: "success", text: S.common.copied(label) });
    } catch { setManual(true); }
  }
  return (
    <span className="inline-flex items-center gap-1">
      <button type="button" onClick={copy} aria-label={S.common.copy(label)} title={S.common.copy(label)} className="btn border-transparent px-2">
        {done ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
      </button>
      {manual && (<>
        <input readOnly value={text} autoFocus onFocus={(e) => e.target.select()} onBlur={() => setManual(false)}
          aria-label={label} className="w-40 rounded border border-border-control bg-surface px-1 font-mono text-xs" />
        <span className="text-xs text-text-muted">{S.common.pressCtrlC}</span>
      </>)}
    </span>
  );
}
