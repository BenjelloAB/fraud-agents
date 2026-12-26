"use client";
import { X } from "lucide-react";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { S } from "@/lib/strings";

export interface Toast { kind: "success" | "error" | "info"; text: string; action?: { label: string; onClick: () => void }; }
const Ctx = createContext<{ toast: (t: Toast) => void } | null>(null);
export function useToast() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useToast must be used inside <Toaster>");
  return ctx;
}

export function Toaster({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<(Toast & { id: number })[]>([]);
  const close = useCallback((id: number) => setItems((l) => l.filter((t) => t.id !== id)), []);
  const toast = useCallback((t: Toast) => {
    const id = Date.now() + Math.random();
    setItems((l) => [...l, { ...t, id }]);
    if (t.kind !== "error") setTimeout(() => close(id), 5000);   // errors stay until closed
  }, [close]);
  const value = useMemo(() => ({ toast }), [toast]);
  return (
    <Ctx.Provider value={value}>
      {children}
      <div aria-live="polite" className="fixed bottom-4 right-4 z-50 flex w-[360px] max-w-[calc(100vw-2rem)] flex-col gap-2 max-sm:bottom-20">
        {items.map((t) => (
          <div key={t.id} role={t.kind === "error" ? "alert" : "status"}
            className={`flex items-start gap-2 rounded-lg border bg-elevated p-3 shadow-pop ${t.kind === "error" ? "border-l-4 border-l-block" : t.kind === "success" ? "border-l-4 border-l-approve" : ""}`}>
            <span className="flex-1">{t.text}</span>
            {t.action && <button type="button" className="btn" onClick={t.action.onClick}>{t.action.label}</button>}
            <button type="button" aria-label={S.nav.close} className="btn border-transparent" onClick={() => close(t.id)}><X size={14} /></button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
