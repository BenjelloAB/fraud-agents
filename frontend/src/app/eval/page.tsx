"use client";
import { Inbox } from "lucide-react";
import { useEffect, useState } from "react";
import { EmptyState, ErrorBanner, SkeletonBlock } from "@/components/atoms";
import { A1Chart } from "@/components/eval/A1Chart";
import { A5Chart } from "@/components/eval/A5Chart";
import { A8Chart } from "@/components/eval/A8Chart";
import { EvalTabs } from "@/components/eval/EvalTabs";
import { InjectionChart } from "@/components/eval/InjectionChart";
import { LiveSubsetCard } from "@/components/eval/LiveSubsetCard";
import { Fields, Table, Tags, show, type J } from "@/components/eval/parts";
import { SegmentDots } from "@/components/eval/SegmentDots";
import { SourceFileLink } from "@/components/eval/SourceFileLink";
import { SystemSummaryTable } from "@/components/eval/SystemSummaryTable";
import { useShell } from "@/components/shell";
import { api } from "@/lib/api";

const TABS = [["m10_system_level", "System"], ["m10_model_level", "Models"], ["a1", "A1 Graph lift"], ["a2", "A2 Signals"], ["a3", "A3 Topology"], ["a5", "A5 LLM vs rule"], ["a6", "A6 Guard band"], ["a7", "A7 Code-as-Action"], ["a8", "A8 Sensitivity"], ["m10_injection_suite", "Injection"], ["m10_segments", "Segments"], ["m10_llm_live_groq_ieee", "Live LLM subset"]];
const FILES: Record<string, string> = { a1: "ablations/a1_graph_lift", a2: "ablations/a2_signal_removal", a3: "ablations/a3_topology", a5: "ablations/a5_llm_vs_rule", a6: "ablations/a6_guard_band", a7: "ablations/a7_code_action", a8: "ablations/a8_sensitivity" };
const MODEL = ["file", "pr_auc", "recall_at_90_precision", "recall_at_1pct_fpr", "alert_rate", "fpr_legit", "expected_cost", "brier", "new_entities_pr_auc", "status"];

export default function EvalPage() {
  const [summary, setSummary] = useState<J>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState(TABS[0][0]);
  const [paysim, setPaysim] = useState(false);
  const { setView } = useShell();
  useEffect(() => {
    const m = summary?.m10_system_level;
    if (m) {
  const prov = Object.fromEntries(
    Object.entries(m).filter(([, v]) => v !== null && typeof v !== "object")
  );
  setView({ llmMode: m.llm_mode, provenance: prov });
}
    return () => setView({});
  }, [summary, setView]);
  useEffect(() => { api.metricsSummary().then(setSummary).catch((e: Error) => setError(e.message)); }, []);
  if (error) return <ErrorBanner title="Couldn’t load evaluation" detail={error} />;
  if (!summary) return <SkeletonBlock height={320} />;
  const d: J = summary[tab], p: J = summary.m10_system_level ?? {};
  const missingKeys = ["git_commit", "model_version", "prompt_version", "cost_matrix_version", "seed"].filter((k) => p[k] === undefined);
  const path = `reports/${FILES[tab] ?? `metrics/${tab}`}.json`;

  function body() {
    if (!d || d.status === "skipped" || d.status === "error") return <EmptyState icon={<Inbox aria-hidden />} title="Not run" body={d?.reason} />;
    switch (tab) {
      case "m10_system_level": return <SystemSummaryTable rows={d.rows ?? []} llmMode={d.llm_mode ?? "fake"} />;
      case "m10_model_level": return <Table cols={[...MODEL, ""]} rows={(d.rows ?? []).map((r: J) => [...MODEL.map((k) => k === "status" && r[k] ? "unparsed" : r[k]), <Tags key={r.file} name={r.file ?? ""} />])} />;
      case "a1": return <>
        <label><input type="checkbox" checked={paysim} onChange={(e) => setPaysim(e.target.checked)} /> Include PaySim (synthetic)</label>
        {Object.entries<J>(d.models ?? {}).filter(([t]) => paysim || t === "ieee").map(([t, m]) => <div key={t}>
          {m.flags?.map((f: string) => <p key={f} className="text-block">⚠ {f}</p>)}<A1Chart tag={t} variants={m.variants ?? {}} /></div>)}
      </>;
      case "a5": return <A5Chart data={d} />;
      case "a8": return <>{Object.entries<J>(d).filter(([, v]) => v?.cost_sensitivity).map(([t, v]) => <section key={t}><h3>{t} <Tags name={t} /></h3>
        <A8Chart rows={v.cost_sensitivity} /><p>Label-delay sensitivity: {show(v.label_delay_sensitivity?.status)} {v.label_delay_sensitivity?.reason}</p></section>)}</>;
      case "m10_injection_suite": return <InjectionChart data={d} />;
      case "m10_segments": return <SegmentDots data={d} />;
      case "m10_llm_live_groq_ieee": return <LiveSubsetCard data={d} />;
      default: return <Fields data={d} />;
    }
  }
  return <div className="space-y-4">
    {missingKeys.length > 0 && <p className="font-mono text-text-muted">{missingKeys.join(", ")}: —</p>}
    <EvalTabs active={tab} onChange={setTab} tabs={TABS.map(([id, title]) => ({ id, title, status: summary[id]?.status === "error" ? "error" : !summary[id] || summary[id].status === "skipped" ? "skipped" : "ok" }))} />
    <div role="tabpanel" className="space-y-4">{body()}<SourceFileLink path={path} /></div>
  </div>;
}
