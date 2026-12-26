"use client";
import { BarChart3, Table2 } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { APPEARANCE_EVENT } from "@/lib/theme";
import { S } from "@/lib/strings";

const TOKENS = ["approve", "approve-tint", "challenge", "hold", "block", "text-primary", "text-secondary",
  "text-muted", "border-subtle", "border-default", "bg-surface"] as const;
export type ChartColors = Record<(typeof TOKENS)[number], string>;

/** Reads the CSS variables and re-reads on theme or density change. */
export function useChartStyle() {
  const [style, setStyle] = useState<{ c: ChartColors; animate: boolean; projector: boolean } | null>(null);
  useEffect(() => {
    const read = () => {
      const css = getComputedStyle(document.documentElement);
      setStyle({
        c: Object.fromEntries(TOKENS.map((t) => [t, `rgb(${css.getPropertyValue(`--${t}`).trim().replace(/ /g, ",")})`])) as ChartColors,
        animate: !matchMedia("(prefers-reduced-motion: reduce)").matches,
        projector: document.documentElement.dataset.density === "projector",
      });
    };
    read();
    window.addEventListener(APPEARANCE_EVENT, read);
    return () => window.removeEventListener(APPEARANCE_EVENT, read);
  }, []);
  return style;
}

export function ChartFrame({ title, reading, ariaLabel, table, children, source }: {
  title: string; reading: string; ariaLabel: string; table: ReactNode; children: ReactNode; source?: string;
}) {
  const [asTable, setAsTable] = useState(false);
  return (
    <figure className="min-w-0">
      <figcaption className="mb-2 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-[0.9375rem] font-semibold leading-5">{title}</h3>
          <p className="text-text-secondary">{reading}</p>
        </div>
        <button type="button" className="btn" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>
          {asTable ? <BarChart3 size={14} aria-hidden /> : <Table2 size={14} aria-hidden />}{asTable ? S.chart.asChart : S.chart.asTable}
        </button>
      </figcaption>
      {asTable
        ? <div className="overflow-x-auto [&_td]:px-3 [&_td]:py-2 [&_th]:px-3 [&_th]:py-2 [&_th]:text-left [&_th]:font-medium [&_tr]:border-b">{table}</div>
        : <div role="img" aria-label={ariaLabel}>{children}</div>}
      {source && <p className="mt-1 font-mono text-xs text-text-muted">{S.chart.source}: {source}</p>}
    </figure>
  );
}
