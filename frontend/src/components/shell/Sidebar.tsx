"use client";
import { Activity, FlaskConical, Inbox, ListChecks, PanelLeftClose, PanelLeftOpen, TrendingUp, Waypoints, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useToast } from "@/components/atoms/Toaster";
import { DASH } from "@/lib/format";
import { S } from "@/lib/strings";

export function Logo() {
  return (
    <svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor" aria-hidden className="shrink-0 text-text-primary">
      <rect x="3" y="6" width="3.5" height="16" rx="1" opacity=".4" /><rect x="8" y="14" width="3.5" height="8" rx="1" />
      <rect x="13" y="9" width="3.5" height="13" rx="1" opacity=".4" /><rect x="18" y="2" width="3.5" height="20" rx="1" opacity=".4" />
    </svg>
  );
}

export const NAV: { group: string; items: { href: string; label: string; icon: LucideIcon }[] }[] = [
  { group: S.nav.review, items: [
    { href: "/cases", label: S.nav.cases, icon: ListChecks }, { href: "/graph", label: S.nav.graph, icon: Waypoints },
    { href: "/queue", label: S.nav.queue, icon: Inbox }] },
  { group: S.nav.observe, items: [
    { href: "/traces", label: S.nav.traces, icon: Activity }, { href: "/eval", label: S.nav.eval, icon: FlaskConical },
    { href: "/drift", label: S.nav.drift, icon: TrendingUp }] },
];

export function QueueBadge({ count }: { count: number }) {
  const previous = useRef(count);
  const [tick, setTick] = useState(0);
  useEffect(() => { if (count > previous.current) setTick((t) => t + 1); previous.current = count; }, [count]);
  if (count <= 0) return null;
  return <span key={tick} aria-hidden className={`rounded-full border border-pending/40 bg-pending-tint px-1.5 font-mono text-xs tabular-nums text-pending ${tick ? "badge-tick" : ""}`}>{count > 99 ? "99+" : count}</span>;
}

export interface Versions { model_version?: string; prompt_version?: string; cost_matrix_version?: string; git_commit?: string; }

export function Sidebar({ collapsed, onToggle, pendingCount, versions, onNavigate }: {
  collapsed: boolean; onToggle: () => void; pendingCount: number; versions: Versions; onNavigate?: () => void;
}) {
  const path = usePathname();
  const { toast } = useToast();
  async function copyCommit() {
    if (!versions.git_commit) return;
    try { await navigator.clipboard.writeText(versions.git_commit); toast({ kind: "success", text: S.common.copied("git_commit") }); }
    catch { toast({ kind: "info", text: `${versions.git_commit} (${S.common.pressCtrlC})` }); }
  }
  return (
    <div className={`flex h-full flex-col border-r bg-surface ${collapsed ? "w-14" : "w-[232px]"}`}>
      <div className="flex h-14 shrink-0 items-center gap-2 border-b px-4">
        <Logo />
        {!collapsed && <span className="min-w-0 leading-4"><span className="block font-semibold">{S.product}</span>
          <span className="block truncate text-xs text-text-muted">{S.subtitle}</span></span>}
      </div>
      <nav aria-label={S.nav.main} className="flex-1 overflow-y-auto p-2">
        {NAV.map((g) => (
          <div key={g.group} className="mb-3">
            {!collapsed && <p className="px-2 py-1 text-[0.8125rem] text-text-muted">{g.group}</p>}
            {g.items.map(({ href, label, icon: Icon }) => {
              const active = path === href || path.startsWith(`${href}/`);
              const queue = href === "/queue";
              return (
                <Link key={href} href={href} onClick={onNavigate} aria-current={active ? "page" : undefined} title={collapsed ? label : undefined}
                  aria-label={queue && pendingCount > 0 ? S.nav.pending(pendingCount) : label}
                  className={`relative flex min-h-9 items-center gap-2 rounded border-l-2 px-2 transition-colors duration-[120ms] hover:bg-hover ${active ? "border-l-text-primary bg-hover font-medium" : "border-l-transparent text-text-secondary"}`}>
                  <Icon size={16} aria-hidden />
                  {!collapsed && <span className="flex-1">{label}</span>}
                  {queue && <span className={collapsed ? "absolute -right-1 -top-1" : ""}><QueueBadge count={pendingCount} /></span>}
                </Link>
              );
            })}
          </div>
        ))}
      </nav>
      <button type="button" className="btn m-2 border-transparent" onClick={onToggle} aria-label={collapsed ? S.nav.expand : S.nav.collapse}>
        {collapsed ? <PanelLeftOpen size={16} aria-hidden /> : <PanelLeftClose size={16} aria-hidden />}
      </button>
      {!collapsed && (
        <button type="button" onClick={copyCommit} title={S.nav.copyCommit} className="border-t p-3 text-left font-mono text-xs text-text-muted">
          {(["model_version", "prompt_version", "cost_matrix_version", "git_commit"] as const).map((k) =>
            <span key={k} className="block truncate">{k} {versions[k] ?? DASH}</span>)}
        </button>
      )}
    </div>
  );
}
