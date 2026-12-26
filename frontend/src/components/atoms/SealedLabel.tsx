import { Lock } from "lucide-react";
import { S } from "@/lib/strings";

export function SealedLabel({ text = S.common.sealed }: { text?: string }) {
  return <span className="flex items-center gap-1 text-xs text-text-muted"><Lock size={12} aria-hidden />{text}</span>;
}
