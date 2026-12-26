"use client";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ErrorBanner } from "@/components/atoms/ErrorBanner";
import { Toaster, useToast } from "@/components/atoms/Toaster";
import { useHotkeys } from "@/hooks/useHotkeys";
import { api, API_URL, analystKey, KEY_EVENT } from "@/lib/api";
import { S } from "@/lib/strings";
import { APPEARANCE_EVENT, getDensity, toggleDensity, toggleTheme } from "@/lib/theme";
import type { DatasetTag, Health } from "@/types/contracts";
import { CommandPalette } from "./CommandPalette";
import { KeyHelp } from "./KeyHelp";
import { ProvenanceStrip, type ProvenanceStripProps } from "./ProvenanceStrip";
import { NAV, QueueBadge, Sidebar, type Versions } from "./Sidebar";
import { TopBar } from "./TopBar";
import Link from "next/link";

const POLL_MS = 10_000;
const TAGS: DatasetTag[] = ["ieee", "paysim_without_balances", "paysim_with_balances"];

interface ShellState {
  tag: DatasetTag; setTag: (t: DatasetTag) => void;
  health: Health | null; apiDown: boolean; pendingCount: number;
  /** call after resolving a review, or from a Retry button */
  refresh: () => void;
  /** pages publish the provenance of the data in view; pass {} on unmount */
  setView: (v: ProvenanceStripProps) => void;
}
const Ctx = createContext<ShellState | null>(null);
export function useShell() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useShell must be used inside <AppShell>");
  return ctx;
}

function Frame({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const { toast } = useToast();
  const [tag, setTagState] = useState<DatasetTag>("ieee");
  const [health, setHealth] = useState<Health | null>(null);
  const [apiDown, setApiDown] = useState(false);
  const [pendingCount, setPending] = useState(0);
  const [versions, setVersions] = useState<Versions>({});
  const [view, setView] = useState<ProvenanceStripProps>({});
  const [palette, setPalette] = useState(false);
  const [help, setHelp] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [manual, setManual] = useState<boolean | null>(null);
  const [auto, setAuto] = useState(false);
  const busy = useRef(false);

  const refresh = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    const [h, q] = await Promise.allSettled([api.health(), api.queue()]);
    busy.current = false;
    setApiDown(h.status === "rejected");
    if (h.status === "fulfilled") setHealth(h.value);
    if (q.status === "fulfilled") setPending(q.value.count);      // otherwise keep the last known count
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(refresh, POLL_MS);
    window.addEventListener("focus", refresh);
    return () => { clearInterval(timer); window.removeEventListener("focus", refresh); };
  }, [refresh]);

  useEffect(() => {
    if (apiDown) return;
    api.metricsSummary().then((m) => {
      const block = m.m10_system_level as Record<string, unknown>;
      const pick = (k: string) => (typeof block[k] === "string" ? (block[k] as string) : undefined);
      setVersions({ model_version: pick("model_version"), prompt_version: pick("prompt_version"),
        cost_matrix_version: pick("cost_matrix_version"), git_commit: pick("git_commit") });
    }).catch(() => undefined);
  }, [apiDown]);

  useEffect(() => {                          // ?tag= wins, then sessionStorage; keep the URL in step on navigation
    const url = new URL(window.location.href);
    const fromUrl = url.searchParams.get("tag") as DatasetTag | null;
    const stored = sessionStorage.getItem("fa.tag") as DatasetTag | null;
    const next = [fromUrl, stored].find((t): t is DatasetTag => !!t && TAGS.includes(t)) ?? "ieee";
    setTagState(next); sessionStorage.setItem("fa.tag", next);
    if (!fromUrl && next !== "ieee") { url.searchParams.set("tag", next); window.history.replaceState(null, "", url); }
    setDrawer(false);
  }, [path]);

  const setTag = useCallback((t: DatasetTag) => {
    setTagState(t); sessionStorage.setItem("fa.tag", t);
    const url = new URL(window.location.href);
    url.searchParams.set("tag", t);
    router.replace(url.pathname + url.search, { scroll: false });
  }, [router]);

  useEffect(() => {
    const stored = sessionStorage.getItem("fa.sidebar");
    if (stored) setManual(stored === "collapsed");
    const sync = () => setAuto(window.innerWidth < 1280 || getDensity() === "projector");
    sync();
    window.addEventListener("resize", sync); window.addEventListener(APPEARANCE_EVENT, sync);
    return () => { window.removeEventListener("resize", sync); window.removeEventListener(APPEARANCE_EVENT, sync); };
  }, []);
  const collapsed = manual ?? auto;
  const toggleSidebar = () => { setManual(!collapsed); sessionStorage.setItem("fa.sidebar", collapsed ? "expanded" : "collapsed"); };

  useEffect(() => {                                           // analyst key idle timeout
    const onKey = (e: Event) => { if ((e as CustomEvent).detail === "idle") toast({ kind: "info", text: S.common.keyIdle }); };
    window.addEventListener(KEY_EVENT, onKey);
    const timer = setInterval(() => analystKey.get(), 30_000);
    return () => { window.removeEventListener(KEY_EVENT, onKey); clearInterval(timer); };
  }, [toast]);

  useHotkeys({ palette: () => setPalette(true), help: () => setHelp(true), go: (r) => router.push(r),
    projector: toggleDensity, theme: toggleTheme, escape: () => setDrawer(false) });

  const section = NAV.flatMap((g) => g.items).find((i) => path === i.href || path.startsWith(`${i.href}/`));
  const titles = S.titles as Record<string, string>;
  const title = section ? titles[section.href.slice(1)] : S.product;
  const caseId = path.startsWith("/cases/") ? decodeURIComponent(path.split("/")[2] ?? "") : undefined;
  const state = useMemo<ShellState>(() => ({ tag, setTag, health, apiDown, pendingCount, refresh, setView }),
    [tag, setTag, health, apiDown, pendingCount, refresh]);
  const side = { pendingCount, versions };

  return (
    <Ctx.Provider value={state}>
      <a href="#content" className="sr-only z-50 rounded bg-elevated p-2 focus:not-sr-only focus:fixed focus:left-2 focus:top-2">{S.skip}</a>
      <div className="flex min-h-screen">
        <div className="sticky top-0 hidden h-screen shrink-0 lg:block"><Sidebar collapsed={collapsed} onToggle={toggleSidebar} {...side} /></div>
        {drawer && (
          <div className="fixed inset-0 z-40 lg:hidden" onKeyDown={(e) => e.key === "Escape" && setDrawer(false)}>
            <button type="button" aria-label={S.nav.close} className="absolute inset-0 bg-black/50" onClick={() => setDrawer(false)} />
            <div className="relative h-full w-[280px] [&>div]:w-full"><Sidebar collapsed={false} onToggle={() => setDrawer(false)} onNavigate={() => setDrawer(false)} {...side} /></div>
          </div>
        )}
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar title={title} caseId={caseId} tag={tag} onTag={setTag} health={health} apiDown={apiDown}
            onFind={() => setPalette(true)} onMenu={() => setDrawer(true)} />
          <ProvenanceStrip {...view} tag={view.tag ?? tag} />
          {apiDown && <ErrorBanner title={S.errors.apiTitle(API_URL)} onRetry={refresh} />}
          <main id="content" tabIndex={-1} className="mx-auto w-full max-w-[1760px] flex-1 p-6 max-sm:p-4 max-sm:pb-20">{children}</main>
        </div>
      </div>
      <nav aria-label={S.nav.main} className="fixed inset-x-0 bottom-0 z-30 grid h-14 grid-cols-6 border-t bg-surface sm:hidden">
        {NAV.flatMap((g) => g.items).map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} aria-current={section?.href === href ? "page" : undefined}
            aria-label={href === "/queue" && pendingCount > 0 ? S.nav.pending(pendingCount) : label}
            className={`relative flex flex-col items-center justify-center text-xs ${section?.href === href ? "bg-hover font-medium" : "text-text-secondary"}`}>
            <Icon size={18} aria-hidden />{label}
            {href === "/queue" && <span className="absolute right-1 top-0.5"><QueueBadge count={pendingCount} /></span>}
          </Link>
        ))}
      </nav>
      <CommandPalette open={palette} onClose={() => setPalette(false)} />
      <KeyHelp open={help} onClose={() => setHelp(false)} />
    </Ctx.Provider>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  return <Toaster><Frame>{children}</Frame></Toaster>;
}
