"use client";
import { Menu, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { CopyButton } from "@/components/atoms/CopyButton";
import { S } from "@/lib/strings";
import type { DatasetTag, Health } from "@/types/contracts";
import { DatasetSwitcher } from "./DatasetSwitcher";
import { DensityToggle } from "./DensityToggle";
import { HealthPill } from "./HealthPill";
import { LlmModePill } from "./LlmModePill";
import { ThemeToggle } from "./ThemeToggle";

export function TopBar({ title, caseId, tag, onTag, health, apiDown, onFind, onMenu }: {
  title: string; caseId?: string; tag: DatasetTag; onTag: (t: DatasetTag) => void;
  health: Health | null; apiDown: boolean; onFind: () => void; onMenu: () => void;
}) {
  const [hint, setHint] = useState("Ctrl K");
  useEffect(() => { if (/Mac|iPhone|iPad/.test(navigator.userAgent)) setHint("Cmd K"); }, []);
  const pills = (
    <>
      {(health || apiDown) && <HealthPill api={apiDown ? "down" : health!.status} neo4j={apiDown ? undefined : health?.neo4j} />}
      {health && !apiDown && <LlmModePill mode={health.llm_mode} provider={health.provider} model={health.model} />}
    </>
  );
  return (
    <header className="sticky top-0 z-20 flex min-h-14 flex-wrap items-center gap-2 border-b bg-surface px-4 py-1">
      <button type="button" className="btn border-transparent sm:max-lg:inline-flex lg:hidden max-sm:hidden" aria-label={S.nav.menu} onClick={onMenu}><Menu size={18} aria-hidden /></button>
      <div className="mr-auto flex min-w-0 items-center gap-2">
        <h1 className="truncate text-[1.375rem] font-semibold leading-7">{title}</h1>
        {caseId && <><span className="truncate font-mono text-[0.8125rem]">{caseId}</span><CopyButton text={caseId} label="case ID" /></>}
      </div>
      <DatasetSwitcher value={tag} onChange={onTag} />
      <button type="button" className="btn" onClick={onFind}>
        <Search size={14} aria-hidden />{S.palette.open}<kbd className="font-mono text-xs text-text-muted">{hint}</kbd>
      </button>
      <div className="hidden items-center gap-2 lg:flex">{pills}</div>
      <details className="relative lg:hidden">
        <summary className="btn cursor-pointer list-none">{S.health.status}</summary>
        <div className="absolute right-0 z-30 mt-1 flex w-max flex-col items-start gap-2 rounded-lg border border-border-default bg-elevated p-3 shadow-pop">{pills}</div>
      </details>
      <ThemeToggle /><DensityToggle />
    </header>
  );
}
