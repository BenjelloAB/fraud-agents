"use client";
import { useEffect, useRef } from "react";
import { S } from "@/lib/strings";

/** Native modal <dialog>: traps focus, closes on Esc and restores focus. */
export function useModal(open: boolean) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return ref;
}

export function KeyHelp({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useModal(open);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="keyhelp" className="w-[420px] max-w-[calc(100vw-2rem)]">
      <div className="p-4">
        <h2 id="keyhelp" className="mb-2 text-lg font-semibold">{S.help.title}</h2>
        <table className="w-full"><tbody>{S.help.rows.map(([k, v]) =>
          <tr key={k} className="border-b"><th scope="row" className="text-left font-mono text-[0.8125rem] font-normal">{k}</th><td>{v}</td></tr>)}</tbody></table>
        <button type="button" className="btn mt-3" onClick={onClose}>{S.nav.close}</button>
      </div>
    </dialog>
  );
}
