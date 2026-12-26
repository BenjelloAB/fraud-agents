export function EvalTabs({ tabs, active, onChange }: { tabs: { id: string; title: string; status: "ok" | "skipped" | "error" }[]; active: string; onChange: (id: string) => void }) {
  return <div role="tablist" className="flex flex-wrap gap-2" onKeyDown={(e) => {
    const d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!d) return;
    const i = (tabs.findIndex((t) => t.id === active) + d + tabs.length) % tabs.length;
    onChange(tabs[i].id);
    (e.currentTarget.children[i] as HTMLElement).focus();
  }}>
    {tabs.map((t) => <button key={t.id} role="tab" className={`btn ${t.id === active ? "bg-hover" : ""}`} aria-selected={t.id === active} tabIndex={t.id === active ? 0 : -1} onClick={() => onChange(t.id)}>
      {t.title}{t.status !== "ok" && ` (${t.status})`}</button>)}
  </div>;
}
