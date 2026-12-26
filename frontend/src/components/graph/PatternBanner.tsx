import type { SuspiciousPattern } from "@/types/contracts";
const COPY: Record<SuspiciousPattern, string> = {
  shared_device_ring: "Shared-device ring: at least 3 entities share an attribute and at least 25% of them are known fraud.",
  mule_chain: "Mule chain: a TRANSFER in was followed by a CASH_OUT within 24 steps for at least 70% of the amount.",
  hub: "Hub: 15 or more distinct counterparties point to this account.",
  none: "No pattern rule fired.",
};
export const PatternBanner = ({ pattern }: { pattern: SuspiciousPattern }) =>
  <p className={pattern === "none" ? "text-text-muted" : `rounded border p-2 ${pattern === "hub" ? "bg-hold-tint text-hold" : "bg-block-tint text-block"}`}>{pattern !== "none" && "⚠ "}{COPY[pattern]}</p>;
