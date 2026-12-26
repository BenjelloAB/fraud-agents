"use client";
import { TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { EmptyState, ErrorBanner, ProvenanceBadge, StatusChip } from "@/components/atoms";
import { GraphCanvas, type GraphEdge, type GraphNode } from "@/components/graph/GraphCanvas";
import { GraphControls } from "@/components/graph/GraphControls";
import { GraphFocusPanel } from "@/components/graph/GraphFocusPanel";
import { GraphLegend } from "@/components/graph/GraphLegend";
import { PatternBanner } from "@/components/graph/PatternBanner";
import { PRESETS } from "@/components/graph/presets";
import { useShell } from "@/components/shell";
import { api } from "@/lib/api";
import type { CaseDetail, CaseSummary, Neighborhood } from "@/types/contracts";

const NODE: Record<string, GraphNode["type"]> = { Transaction: "transaction", Entity: "entity", Account: "entity", Device: "device", EmailDomain: "email", Address: "address" };
const REL: Record<string, GraphEdge["type"]> = { USED: "USED_DEVICE", MADE: "PAID_WITH" };

export default function GraphPage() {
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [caseId, setCaseId] = useState("");
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [hood, setHood] = useState<Neighborhood | null>(null);
  const [error, setError] = useState("");
  const { health, setView: publish } = useShell();
  const offline = health?.neo4j === "offline";
  const [preset, setPreset] = useState<"case" | keyof typeof PRESETS>("case");
  const [hops, setHops] = useState<1 | 2 | 3>(2);
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState<{ s: number; t: [number, number] }>({ s: 1, t: [0, 0] });

  useEffect(() => {
    api.cases({ limit: 50 }).then((p) => { setCases(p.items); setCaseId(new URLSearchParams(location.search).get("case") ?? p.items[0]?.case_id ?? ""); }).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    if (!caseId) return;
    let live = true;
    setDetail(null); setHood(null); setError(""); setSelected(null);
    const fail = (e: Error) => { if (live) setError(e.message); };
    api.caseDetail(caseId).then((d) => { if (live) setDetail(d); }).catch(fail);
    api.neighborhood(caseId, hops).then((h) => { if (live) setHood(h); }).catch(fail);
    return () => { live = false; };
  }, [caseId, hops]);

  useEffect(() => {
    const tag = preset === "paysim_chain" ? "paysim_without_balances" : preset === "ieee_ring" ? "ieee" : detail?.tag;
    publish({ tag, llmMode: health?.llm_mode });
    return () => publish({});
  }, [preset, detail, health?.llm_mode, publish]);

  const demo = preset === "case" ? null : PRESETS[preset];
  const evidence = demo ? null : detail?.graph_evidence ?? null;
  const nodes: GraphNode[] = demo?.nodes ?? (hood?.nodes ?? []).map((n) => ({ ...n, type: n.is_focus && detail?.dataset === "paysim" && (evidence?.in_degree ?? 0) >= 15 ? "mule_sink" : NODE[n.type] ?? "entity" }));
  const edges: GraphEdge[] = demo?.edges ?? (hood?.edges ?? []).map((e) => ({ source: e.source, target: e.target, type: REL[e.type] ?? (e.type as GraphEdge["type"]), step: e.step ?? undefined, first_seen: e.first_seen ?? undefined, amount: e.amount ?? undefined }));
  const synthetic = preset === "paysim_chain" || preset === "ieee_ring" || detail?.dataset === "paysim" || hood?.illustrative;

  return <div className="space-y-3">
    <label>Case <select value={caseId} onChange={(e) => setCaseId(e.target.value)}>{cases.map((c) => <option key={c.case_id}>{c.case_id}</option>)}</select></label>
    <GraphControls hops={hops} onHops={setHops} preset={preset} onPreset={(p) => { setPreset(p as typeof preset); setSelected(null); setView({ s: 1, t: [0, 0] }); }}
      onZoom={(d) => setView((v) => ({ ...v, s: Math.min(3, Math.max(0.5, v.s + 0.2 * d)) }))} onReset={() => setView({ s: 1, t: [0, 0] })} />
    {synthetic && <ProvenanceBadge kind="SYNTHETIC" />}
    {(demo || hood?.illustrative) && <p>Illustrative layout, not a real case</p>}
    {(demo || evidence) && <PatternBanner pattern={demo?.pattern ?? evidence!.suspicious_pattern} />}
    {!demo && error && <ErrorBanner title="Couldn’t load the graph" detail={error} />}
    {!demo && hood?.truncated && <p>Showing {hood.returned} neighbors (limit {hood.limit}). Narrow the case or hops.</p>}
    <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
      {!demo && offline ? <div><StatusChip status="degraded" /><EmptyState icon={<TriangleAlert aria-hidden />} title="Live neighborhood unavailable (Neo4j is offline)" /></div>
        : <GraphCanvas nodes={nodes} edges={edges} preset={preset} focusId={demo?.focus ?? hood?.nodes.find((n) => n.is_focus)?.id} selectedId={selected} onSelect={setSelected} scale={view.s} translate={view.t} onView={(s, t) => setView({ s, t })} />}
      <GraphFocusPanel node={nodes.find((n) => n.id === selected) ?? null} edges={edges} evidence={evidence} />
    </div>
    <GraphLegend />
    {evidence && <p className="text-text-muted">snapshot {evidence.snapshot_id}, as of {evidence.as_of_time}. Labels used only if label_time ≤ as_of_time.</p>}
  </div>;
}
