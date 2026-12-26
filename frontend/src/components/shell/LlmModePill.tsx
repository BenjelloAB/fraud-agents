import { ProvenanceBadge } from "@/components/atoms/ProvenanceBadge";
import { S } from "@/lib/strings";
import type { LlmMode } from "@/types/contracts";

export function LlmModePill({ mode, provider, model }: { mode: LlmMode; provider?: string | null; model?: string | null }) {
  if (mode === "live") return <ProvenanceBadge kind="LIVE_LLM" title={[provider, model].filter(Boolean).join(" ")} />;
  return <ProvenanceBadge kind="FAKE_LLM" label={mode === "cached" ? S.chips.cached : undefined}
    title={mode === "cached" ? S.health.cachedHint : S.health.fakeHint} />;
}
