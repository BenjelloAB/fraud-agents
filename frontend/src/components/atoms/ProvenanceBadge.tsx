import { Bot, Droplet, FlaskConical, Radio, ShieldBan } from "lucide-react";
import { S } from "@/lib/strings";
import { Chip } from "./ActionChip";

/* LEAK has no token row in UI_SPEC 1.4: it uses the BLOCK tokens (as the A1 flags do) with its own icon. */
const META = {
  SYNTHETIC: [FlaskConical, "text-synthetic bg-synthetic-tint border-synthetic/40 stripes", "rounded-md border-dashed", S.chips.synthetic],
  LEAK: [Droplet, "text-block bg-block-tint border-block/40", "rounded-md border-dashed", S.chips.leak],
  LIVE_LLM: [Radio, "text-live bg-live-tint border-live/40", "rounded-md border-solid", S.chips.live],
  FAKE_LLM: [Bot, "text-fake bg-fake-tint border-fake/40", "rounded-md border-dashed", S.chips.fake],
  GUARDRAIL_BLOCKED: [ShieldBan, "text-guardrail bg-guardrail-tint border-guardrail/40", "rounded-full", S.chips.guardrail],
} as const;
export type ProvenanceKind = keyof typeof META;

export function ProvenanceBadge({ kind, label, title }: { kind: ProvenanceKind; label?: string; title?: string }) {
  const [icon, cls, shape, text] = META[kind];
  return (
    <Chip icon={icon} cls={cls} shape={shape} title={title ?? (kind === "LEAK" ? S.chips.leakHint : undefined)}>
      {kind === "LIVE_LLM" && <span aria-hidden className="pulse-dot h-1.5 w-1.5 rounded-full bg-live" />}
      {label ?? text}
    </Chip>
  );
}
