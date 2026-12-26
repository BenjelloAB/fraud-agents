"use client";
import { useEffect, useRef } from "react";

export interface Hotkeys {
  palette?: () => void; next?: () => void; prev?: () => void; open?: () => void; escape?: () => void;
  go?: (route: string) => void; projector?: () => void; theme?: () => void; help?: () => void;
  approve?: () => void; reject?: () => void; submit?: () => void;
  zoomIn?: () => void; zoomOut?: () => void; zoomReset?: () => void;
}
const ROUTES: Record<string, string> = { c: "/cases", g: "/graph", q: "/queue", t: "/traces", e: "/eval", d: "/drift" };

/** Each caller passes only the keys it owns. Disabled while typing, except Esc and Ctrl+Enter (UI_SPEC 7.2). */
export function useHotkeys(keys: Hotkeys) {
  const ref = useRef(keys);
  ref.current = keys;
  const gAt = useRef(0);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const k = ref.current;
      const el = e.target as HTMLElement | null;
      const typing = !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName));
      const mod = e.ctrlKey || e.metaKey;
      const inDialog = !!document.querySelector("dialog[open]");
      const run = (fn?: () => void) => { if (fn) { e.preventDefault(); fn(); } };
      if (e.key === "Escape") return k.escape?.();
      if (mod && e.key === "Enter") return run(k.submit);
      if (typing || inDialog) return;
      if (mod && e.key.toLowerCase() === "k") return run(k.palette);
      if (mod || e.altKey) return;
      const lower = e.key.toLowerCase();
      if (k.go && Date.now() - gAt.current < 1000 && ROUTES[lower]) {
        gAt.current = 0; e.preventDefault(); return k.go(ROUTES[lower]);
      }
      if (lower === "g" && k.go) { gAt.current = Date.now(); return; }
      if (e.shiftKey && lower === "t") return run(k.theme);
      if (e.key === "?") return run(k.help);
      if (lower === "j") return run(k.next);
      if (lower === "k") return run(k.prev);
      if (lower === "p") return run(k.projector);
      if (lower === "a") return run(k.approve);
      if (lower === "r") return run(k.reject);
      if (e.key === "+" || e.key === "=") return run(k.zoomIn);
      if (e.key === "-") return run(k.zoomOut);
      if (e.key === "0") return run(k.zoomReset);
      if (e.key === "Enter" && !el?.closest("a,button,summary")) return run(k.open);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}
