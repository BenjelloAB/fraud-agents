import { Ban, CircleCheck, CirclePause, Diamond, ShieldQuestion, Star, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { S } from "@/lib/strings";
import type { ActionName } from "@/types/contracts";

export const ACTION_META: Record<ActionName, { icon: LucideIcon; cls: string; token: string }> = {
  APPROVE: { icon: CircleCheck, token: "approve", cls: "text-approve bg-approve-tint border-approve/40" },
  CHALLENGE: { icon: ShieldQuestion, token: "challenge", cls: "text-challenge bg-challenge-tint border-challenge/40" },
  HOLD: { icon: CirclePause, token: "hold", cls: "text-hold bg-hold-tint border-hold/40" },
  BLOCK: { icon: Ban, token: "block", cls: "text-block bg-block-tint border-block/40" },
};
const SIZE = { sm: ["text-xs px-1.5 py-0.5", 12], md: ["text-[0.8125rem] px-2 py-1", 14], lg: ["text-lg px-3 py-2", 28] } as const;

/** Base of every chip: colour + icon + text + shape (never colour alone). */
export function Chip({ icon: Icon, cls, shape, size = "sm", title, children }: {
  icon: LucideIcon; cls: string; shape: string; size?: keyof typeof SIZE; title?: string; children: ReactNode;
}) {
  const [pad, px] = SIZE[size];
  return (
    <span title={title} className={`inline-flex items-center gap-1 whitespace-nowrap border font-medium ${pad} ${shape} ${cls}`}>
      <Icon size={px} aria-hidden />{children}
    </span>
  );
}

export function ActionChip({ action, size = "sm", marker }: { action: ActionName; size?: "sm" | "md" | "lg"; marker?: "optimal" | "decision" }) {
  const m = ACTION_META[action];
  return (
    <span className="inline-flex items-center gap-1">
      <Chip icon={m.icon} cls={m.cls} shape="rounded-md border-solid" size={size}>{action}</Chip>
      {marker && (
        <span className="inline-flex items-center gap-1 text-xs text-text-primary">
          {marker === "optimal" ? <Star size={12} aria-hidden /> : <Diamond size={12} aria-hidden />}
          {marker === "optimal" ? S.chips.optimal : S.chips.decision}
        </span>
      )}
    </span>
  );
}
