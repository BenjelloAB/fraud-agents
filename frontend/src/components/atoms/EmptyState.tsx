import type { ReactNode } from "react";
import { S } from "@/lib/strings";
import { CopyButton } from "./CopyButton";

export function EmptyState({ icon, title, body, command, action }: {
  icon: ReactNode; title: string; body?: string; command?: string; action?: { label: string; onClick: () => void };
}) {
  return (
    <div className="flex flex-col items-center gap-2 px-4 py-12 text-center">
      <span aria-hidden className="text-text-muted">{icon}</span>
      <h2 className="text-lg font-semibold leading-6">{title}</h2>
      {body && <p className="max-w-[60ch] text-text-secondary">{body}</p>}
      {command && <span className="flex items-center gap-1 rounded border bg-surface pl-3 font-mono text-[0.8125rem]">{command}<CopyButton text={command} label="command" /></span>}
      {action && <button type="button" className="btn mt-2" onClick={action.onClick}>{action.label}</button>}
    </div>
  );
}
