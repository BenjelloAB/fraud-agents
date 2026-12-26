"use client";
import { Inbox } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorBanner, JsonDrawer, SkeletonBlock } from "@/components/atoms";
import { ShapBars } from "@/components/charts";
import { useShell } from "@/components/shell";
import { useHotkeys } from "@/hooks/useHotkeys";
import { api } from "@/lib/api";
import type { ApiConfig, CaseDetail, CaseSummary, TraceEvent } from "@/types/contracts";
import { BehaviorCard } from "./BehaviorCard";
import { BudgetMeters } from "./BudgetMeters";
import { CaseHeader } from "./CaseHeader";
import { CaseList, type CaseFilters } from "./CaseList";
import { DecisionCard } from "./DecisionCard";
import { GraphCard } from "./GraphCard";
import { Card } from "./parts";
import { PlanCard } from "./PlanCard";
import { RiskCard } from "./RiskCard";
import { RoutingPath } from "./RoutingPath";
import { SimilarCasesCard } from "./SimilarCasesCard";

const REASON: Record<string, string> = { max_llm_calls: "The run used all 5 allowed model calls.", max_tokens: "The run hit the 4 000-token budget.", max_plan_steps: "The plan exceeded its step limit.", max_backtracks: "The supervisor asked to repeat the graph step more than once.", plan_exhausted_without_decision: "The plan finished without a decision step.", no_risk_assessment: "No risk assessment was produced." };
const why = (r: string | null) => !r ? null : r.startsWith("decide:") ? `The decision step failed (${r.slice(7)}).` : REASON[r] ?? r;

export function CaseWorkspace({ caseId }: { caseId?: string }) {
  const router = useRouter();
  const { tag, health, setView } = useShell();
  const [filters, setFilters] = useState<CaseFilters | null>(null);
  const [items, setItems] = useState<CaseSummary[] | null>(null);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [config, setConfig] = useState<ApiConfig>();
  const [listError, setListError] = useState("");
  const [error, setError] = useState("");
  const [traces, setTraces] = useState<TraceEvent[]>([]);
  const [json, setJson] = useState(false);
  const [retry, setRetry] = useState(0);
  const open = useCallback((id: string) => router.push(`/cases/${encodeURIComponent(id)}`), [router]);

  useEffect(() => {
    setFilters(new URLSearchParams(location.search).get("human_required") === "true" ? { human_required: true } : {});
    api.config().then(setConfig).catch(() => {});
  }, []);
  useEffect(() => {
    if (!filters) return;
    const c = new AbortController();
    setListError("");
    api.cases({ ...filters, tag, limit: 200 }, c.signal).then((p) => {
      setItems(p.items);
      if (!caseId && p.items[0]) router.replace(`/cases/${encodeURIComponent(p.items[0].case_id)}`);
    }).catch((e: Error) => { if (!c.signal.aborted) setListError(e.message); });
    return () => c.abort();
  }, [filters, tag, retry, caseId, router]);
  useEffect(() => {
    if (!caseId) return;
    const c = new AbortController();
    setDetail(null); setError(""); setJson(false); setTraces([]);
    api.caseDetail(caseId, c.signal).then(setDetail).catch((e: Error) => { if (!c.signal.aborted) setError(e.message); });
    return () => c.abort();
  }, [caseId, retry]);
  useEffect(() => { setView({ tag: detail?.tag, llmMode: health?.llm_mode }); return () => setView({}); }, [detail?.tag, health?.llm_mode, setView]);

  const move = (d: number) => { if (!items?.length) return; const i = items.findIndex((x) => x.case_id === caseId); open(items[Math.max(0, Math.min(items.length - 1, i + d))].case_id); };
  useHotkeys({ next: () => move(1), prev: () => move(-1), escape: () => setJson(false) });
  const jump = (name: string) => {
    const el = document.getElementById(`f-${name}`);
    if (!el) return;
    el.scrollIntoView({ block: "center" });
    el.classList.remove("cite-pulse"); void el.offsetWidth; el.classList.add("cite-pulse");
  };

  function body() {
    if (error) return <ErrorBanner title="Couldn't load the case" detail={error} onRetry={() => setRetry(retry + 1)} />;
    if (!detail) return caseId ? <SkeletonBlock height={160} lines={4} /> : null;
    const d = detail, risk = d.risk_assessment;
    const fail = (tool: string) => d.tool_errors.find((e) => e.tool === tool);
    const fields = new Set([d.behavior_evidence, d.graph_evidence, risk].flatMap((o) => Object.keys(o ?? {})));
    return <div className="space-y-4">
      <CaseHeader record={d} case={d.case} tag={d.tag} llmMode={health?.llm_mode ?? "cached"} onOpenJson={() => { setJson(true); api.traces({ case_id: d.case_id }).then(setTraces).catch(() => {}); }} />
      {d.degraded && <p className="rounded border bg-degraded-tint p-2 text-degraded">Degraded run: {why(d.degraded_reason)} A deterministic fail-safe chose the action.</p>}
      <div className="grid gap-4 lg:grid-cols-12">
        <PlanCard plan={d.plan} firstTryValid={d.first_try_plan_valid} />
        <Card title="Routing and budget" className="lg:col-span-5"><RoutingPath path={d.routing_path} plan={d.plan} degraded={d.degraded} onNodeClick={(n) => router.push(`/traces?case_id=${encodeURIComponent(d.case_id)}&node=${n}`)} />
          <BudgetMeters llmCalls={d.llm_calls} totalTokens={d.total_tokens} backtracks={d.backtrack_count} limits={config} /></Card>
        <BehaviorCard evidence={d.behavior_evidence} toolError={fail("behavior_analyst")} />
        <GraphCard evidence={d.graph_evidence} toolError={fail("graph_detector")} onOpenGraph={() => router.push(`/graph?case=${encodeURIComponent(d.case_id)}`)} />
        <RiskCard risk={risk} decisionAction={d.decision?.action} guardBand={d.guard_band} dataset={d.dataset} />
        <Card title="Feature impact" className="lg:col-span-5">{risk ? <ShapBars features={risk.top_shap_features} byFamily={risk.shap_by_family} source="risk" /> : <ShapBars features={d.behavior_evidence?.top_shap_features ?? []} source="behavior" />}</Card>
        <DecisionCard decision={d.decision} faithfulness={d.faithfulness} degradedReason={why(d.degraded_reason)} analystNote={d.analyst_note} evidenceFieldNames={fields} onJumpToField={jump} proposedAction={d.proposed_action ?? undefined} />
        <SimilarCasesCard card={d.similar_cases} onOpenCase={open} />
      </div>
      <JsonDrawer open={json} onClose={() => setJson(false)} tabs={[{ id: "record", title: "CaseRecord", data: Object.fromEntries(["case_id", "dataset", "transaction_id", "entity_id", "event_time", "decision_time", "label_time", "behavior_evidence", "graph_evidence", "risk_assessment", "plan", "decision", "analyst_label", "model_version", "prompt_version"].map((k) => [k, d[k as keyof CaseDetail]])) }, { id: "trace", title: "Trace", data: traces }, { id: "raw", title: "Raw state", data: d }]} />
    </div>;
  }

  return <div className="grid gap-4 xl:grid-cols-[320px_1fr]">
    <div>{listError && <ErrorBanner title="Couldn't load cases" detail={listError} onRetry={() => setRetry(retry + 1)} />}
      <CaseList items={items ?? []} loading={!items && !listError} selectedId={caseId} onSelect={open} filters={filters ?? {}} onFilters={setFilters} />
      {items?.length === 0 && <EmptyState icon={<Inbox aria-hidden />} title="No cases loaded for this dataset." body="Start the API, or switch dataset." command="make api" />}</div>
    {body()}
  </div>;
}
