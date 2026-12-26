"use client";
import { Eye, EyeOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";

export function ApiKeyDialog({ open, onSubmit, onCancel, error }: { open: boolean; onSubmit: (key: string) => void; onCancel: () => void; error?: string }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [value, setValue] = useState("");
  const [reveal, setReveal] = useState(false);
  useEffect(() => {
    if (open) ref.current?.showModal();
    else { ref.current?.close(); setValue(""); setReveal(false); }
  }, [open]);
  const use = () => { if (value.trim()) onSubmit(value.trim()); };
  return (
    <dialog ref={ref} onCancel={onCancel} aria-label="Analyst key">
      <div className="w-96 space-y-3 p-4">
        {error && <p role="alert" className="text-block">{error}</p>}
        <label className="block">Analyst key
          <span className="flex gap-2">
            <input className="w-full rounded border bg-surface px-2" type={reveal ? "text" : "password"} autoComplete="off" spellCheck={false}
              value={value} onChange={(e) => setValue(e.target.value)} onKeyDown={(e) => e.key === "Enter" && !e.ctrlKey && use()} />
            <button type="button" className="btn" aria-label="Show key" aria-pressed={reveal} onClick={() => setReveal(!reveal)}>{reveal ? <EyeOff size={14} /> : <Eye size={14} />}</button>
          </span>
        </label>
        <p className="text-text-muted">Stored for this browser tab only. Cleared when you close the tab or lock.</p>
        <div className="flex justify-end gap-2"><button type="button" className="btn" onClick={onCancel}>Cancel</button><button type="button" className="btn" onClick={use}>Use key</button></div>
      </div>
    </dialog>
  );
}
