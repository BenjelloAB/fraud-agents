"use client";
import { Lock } from "lucide-react";
import { useState } from "react";
import { S } from "@/lib/strings";

/** Always a React text node: no HTML, no markdown, no linkification. */
export function UntrustedText({ text, maxChars = 280, label = S.common.untrusted }: { text: string; maxChars?: number; label?: string }) {
  const [open, setOpen] = useState(false);
  const long = text.length > maxChars;
  return (
    <div>
      <span className="mb-1 flex items-center gap-1 text-xs text-text-muted"><Lock size={12} aria-hidden />{label}</span>
      <p className="max-w-[72ch] whitespace-pre-wrap break-words text-base leading-6">
        {long && !open ? `${text.slice(0, maxChars)}…` : text}
      </p>
      {long && <button type="button" aria-expanded={open} className="mt-1 text-xs underline" onClick={() => setOpen(!open)}>
        {open ? S.common.showLess : S.common.showMore}</button>}
    </div>
  );
}
