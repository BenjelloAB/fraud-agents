import { MetricTile, UntrustedText } from "@/components/atoms";
import { hops, prob, sig4 } from "@/lib/format";
import type { GraphEvidence } from "@/types/contracts";
import type { GraphEdge, GraphNode } from "./GraphCanvas";
export function GraphFocusPanel({ node, edges, evidence: e }: { node: GraphNode | null; edges: GraphEdge[]; evidence: GraphEvidence | null }) {
  return <aside className="space-y-2">
    {node ? <><h2>{node.type}</h2><UntrustedText text={node.id} /><p>hop {node.hop}, known fraud: {node.is_known_fraud ? "Yes" : "No"}</p>
      <ul>{edges.filter((x) => x.source === node.id || x.target === node.id).map((x, i) => <li key={i}>{x.type} {x.step ?? x.first_seen} {x.amount}</li>)}</ul></> : <p className="text-text-muted">Select a node.</p>}
    {e && <><h3>Case graph evidence</h3>{([["component_size", e.component_size], ["component_fraud_ratio", prob(e.component_fraud_ratio)], ["community_fraud_rate", prob(e.community_fraud_rate)], ["hops_to_known_fraud", hops(e.hops_to_known_fraud)], ["known_fraud_neighbors_1hop", e.known_fraud_neighbors_1hop], ["known_fraud_neighbors_2hop", e.known_fraud_neighbors_2hop], ["in_degree", e.in_degree], ["pagerank (mean = 1)", sig4(e.pagerank)]] as const).map(([k, v]) => <MetricTile key={k} label={k} value={v} />)}</>}
  </aside>;
}
