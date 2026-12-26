"use client";
import { Inbox } from "lucide-react";
import { useEffect, useState } from "react";
import { DriftChart, SYSTEMS, type Metric, type System } from "@/components/drift/DriftChart";
import { RetrainTimeline, type Cycle } from "@/components/drift/RetrainTimeline";
import { EmptyState, ErrorBanner, MetricTile, ProvenanceBadge, SkeletonBlock } from "@/components/atoms";
import { useShell } from "@/components/shell";
import { api } from "@/lib/api";
import { fixed, prob } from "@/lib/format";
import type { DatasetName, MetricsSummary } from "@/types/contracts";

type Values = Record<string, number | null | undefined>;
type Block = {
  status?: string; reason?: string; error?: string; onset?: number; calibrated_champion?: boolean;
  systems?: Record<System, Values>; retrain_cycles?: Cycle[];
};
const num = (v: number | null | undefined) => v ?? null;

export default function DriftPage() {
  const [summary, setSummary] = useState<MetricsSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { tag, setTag, setView } = useShell();
  const dataset: DatasetName = tag === "ieee" ? "ieee" : "paysim";
  const [metric, setMetric] = useState<Metric>("recall_at_90_precision");
  useEffect(() => {
    api.metricsSummary().then(setSummary).catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => { setView({ tag }); return () => setView({}); }, [tag, setView]);

  if (error) return <ErrorBanner title="Couldn’t load drift results" detail={error} />;
  if (!summary) return <SkeletonBlock height={320} />;

  const block = (summary.a4 as Partial<Record<DatasetName, Block>>)[dataset];
  const systems = block?.status === "skipped" || block?.status === "error" ? undefined : block?.systems;
  const unit = dataset === "ieee" ? "seconds" : "steps";
  const points = systems && (Object.fromEntries(SYSTEMS.map((s) => [s, {
    T0: num(systems[s]?.[`T0_${metric}`]), T1: num(systems[s]?.[`T1_${metric}`]), T2: num(systems[s]?.[`T2_${metric}`]),
    time_to_detect: num(systems[s]?.time_to_detect),
  }])) as Parameters<typeof DriftChart>[0]["systems"]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-4">
        <p><ProvenanceBadge kind="SYNTHETIC" /> Injected drift scenario. Not real fraud.</p>
        <label>Dataset{" "}
          <select value={dataset} onChange={(e) => setTag(e.target.value === "ieee" ? "ieee" : "paysim_without_balances")}>
            <option value="paysim">paysim</option><option value="ieee">ieee</option>
          </select>
        </label>
        <label>Metric{" "}
          <select value={metric} onChange={(e) => setMetric(e.target.value as Metric)}>
            <option value="recall_at_90_precision">Recall at 90% precision</option>
            <option value="recall_at_T0_threshold">Recall at the T0 threshold</option>
          </select>
        </label>
        <span className="tabular-nums">onset {fixed(block?.onset, 0, false)}</span>
      </div>

      {!systems || !points ? (
        <EmptyState icon={<Inbox aria-hidden />} title="No drift results" body={block?.reason ?? block?.error} command="python scripts/run_drift_timeline.py" />
      ) : (
        <>
          {block?.calibrated_champion === false && <p>Champion probabilities are uncalibrated for this run.</p>}
          <div className="grid gap-6 lg:grid-cols-2">
            <DriftChart key={dataset} systems={points} metric={metric} unit={unit} />
            <div className="grid content-start gap-3">
              {SYSTEMS.map((s) => (
                <MetricTile key={s} label={`Time to detect, ${s}`} value={points[s].time_to_detect ?? "Not detected"} unit={points[s].time_to_detect === null ? undefined : unit} />
              ))}
            </div>
          </div>
          <RetrainTimeline cycles={block?.retrain_cycles ?? []} />
          <div className="overflow-x-auto">
            <table className="w-full tabular-nums">
              <thead><tr><th>System</th><th>Block</th><th>Recall at 90% precision</th><th>Recall at T0 threshold</th><th>fpr_legit</th></tr></thead>
              <tbody>
                {SYSTEMS.flatMap((s) => ["T0", "T1", "T2"].map((t) => (
                  <tr key={s + t}><th>{s}</th><td>{t}</td>
                    {["recall_at_90_precision", "recall_at_T0_threshold", "fpr_legit"].map((m) => (
                      <td key={m}>{prob(systems[s]?.[`${t}_${m}`])}</td>
                    ))}
                  </tr>
                )))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <details>
        <summary>About this scenario (manifest.json)</summary>
        <pre className="overflow-x-auto">{JSON.stringify(summary.synthetic_drift_manifest, null, 2)}</pre>
      </details>
    </div>
  );
}
