import { ShieldAlert, TriangleAlert, UserRoundCheck, UserRoundX } from "lucide-react";
import { S } from "@/lib/strings";
import { Chip } from "./ActionChip";

const META = {
  degraded: [TriangleAlert, "text-degraded bg-degraded-tint border-degraded/40", S.chips.degraded],
  pending_human: [UserRoundCheck, "text-pending bg-pending-tint border-pending/40", S.chips.pending],
  overridden: [ShieldAlert, "text-overridden bg-overridden-tint border-overridden/40", S.chips.overridden],
  human_override: [UserRoundX, "text-overridden bg-overridden-tint border-overridden/40", S.chips.humanOverride],
} as const;

/** `ok` deliberately renders nothing. */
export function StatusChip({ status }: { status: "ok" | keyof typeof META }) {
  if (status === "ok") return null;
  const [icon, cls, label] = META[status];
  return <Chip icon={icon} cls={cls} shape="rounded-full">{label}</Chip>;
}
