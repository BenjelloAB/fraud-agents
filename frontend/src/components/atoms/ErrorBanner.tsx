import { CircleX, RotateCcw } from "lucide-react";
import { S } from "@/lib/strings";

export function ErrorBanner({ title, detail, onRetry }: { title: string; detail?: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 border-b border-block/40 bg-block-tint px-6 py-2 text-block">
      <CircleX size={16} aria-hidden />
      <p className="flex-1 font-medium">{title}{detail && <span className="ml-2 font-normal text-text-secondary">{detail}</span>}</p>
      {onRetry && <button type="button" className="btn text-text-primary" onClick={onRetry}><RotateCcw size={14} aria-hidden />{S.errors.retry}</button>}
    </div>
  );
}
