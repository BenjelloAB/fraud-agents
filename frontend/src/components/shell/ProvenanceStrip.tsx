import { ProvenanceBadge } from "@/components/atoms/ProvenanceBadge";
import { fixed } from "@/lib/format";
import { S } from "@/lib/strings";
import type { DatasetTag, LlmMode } from "@/types/contracts";
import { LlmModePill } from "./LlmModePill";

export interface Provenance { git_commit?: string; model_version?: string; prompt_version?: string; cost_matrix_version?: string; seed?: number; }
export interface ProvenanceStripProps { tag?: DatasetTag; n?: number; llmMode?: LlmMode; provenance?: Provenance; }

export function ProvenanceStrip({ tag, n, llmMode, provenance }: ProvenanceStripProps) {
  const paysim = !!tag && tag !== "ieee";
  if (!paysim && !llmMode && n === undefined && !provenance) return null;
  return (
    <div aria-label={S.common.provenance} className="flex min-h-7 flex-wrap items-center gap-3 border-b bg-canvas px-6 py-0.5 text-xs text-text-muted">
      {paysim && <ProvenanceBadge kind="SYNTHETIC" />}
      {tag === "paysim_with_balances" && <ProvenanceBadge kind="LEAK" />}
      {llmMode && <LlmModePill mode={llmMode} />}
      {n !== undefined && <span className="font-mono tabular-nums">{S.common.n} = {fixed(n)}</span>}
      {provenance && Object.entries(provenance).map(([k, v]) => <span key={k} className="font-mono">{k} {String(v ?? "—")}</span>)}
    </div>
  );
}
