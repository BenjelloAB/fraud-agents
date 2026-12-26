import type { ReactNode } from "react";
import { MetricTile } from "@/components/atoms";
import type { ToolError } from "@/types/contracts";
export const Card = ({ title, className = "", children }: { title: string; className?: string; children: ReactNode }) => <section className={`min-w-0 space-y-2 rounded-lg border bg-surface p-4 ${className}`}><h2 className="font-semibold">{title}</h2>{children}</section>;
export const Field = ({ name, value }: { name: string; value: string | number | null }) => <div id={`f-${name}`}><MetricTile label={name} value={value} fieldName={name} /></div>;
export const Failure = ({ e }: { e?: ToolError }) => e ? <p role="alert" className="rounded border bg-block-tint p-2 text-block">{e.tool}: {e.error_type}: {e.message} ({e.retryable ? "Retryable" : "Not retryable"})</p> : null;
export const yes = (v: boolean) => v ? "✓ Yes" : "✕ No";
