import { StatusChip, UntrustedText } from "@/components/atoms";
import type { ActionName } from "@/types/contracts";
export function GuardBandIndicator({ overridden, reason, proposedAction }: { overridden: boolean; reason?: string | null; proposedAction?: ActionName }) {
  return !overridden ? <p className="text-approve">✓ Inside guard band</p> : <div><StatusChip status="overridden" /> Overridden: action replaced by the cost-optimal rule{proposedAction && <p>Arbiter proposed {proposedAction}</p>}{reason && <UntrustedText text={reason} />}</div>;
}
