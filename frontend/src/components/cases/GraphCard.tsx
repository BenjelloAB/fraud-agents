import { SealedLabel } from "@/components/atoms";
import { hops, prob, sig4, signed } from "@/lib/format";
import type { GraphEvidence, ToolError } from "@/types/contracts";
import { Card, Failure, Field } from "./parts";
const PATTERN = { shared_device_ring: "Shared-device ring: at least 3 entities share an attribute and at least 25% of them are known fraud.", mule_chain: "Mule chain: a TRANSFER in was followed by a CASH_OUT within 24 steps for at least 70% of the amount.", hub: "Hub: 15 or more distinct counterparties point to this account." };
export function GraphCard({ evidence: e, toolError, onOpenGraph }: { evidence: GraphEvidence | null; toolError?: ToolError; onOpenGraph: () => void }) {
  return <Card title="Graph evidence" className="lg:col-span-6"><SealedLabel /><Failure e={toolError} />{!e ? <p>Graph step skipped</p> : <>
    {e.suspicious_pattern !== "none" && <div id="f-suspicious_pattern"><p className={`rounded border p-2 ${e.suspicious_pattern === "hub" ? "bg-hold-tint text-hold" : "bg-block-tint text-block"}`}>⚠ {PATTERN[e.suspicious_pattern]}</p></div>}
    {e.entity_is_new && <p className="text-degraded" title="No history in this snapshot, so every graph value is a neutral default, not evidence of safety.">New entity: neutral defaults</p>}
    <div className="grid grid-cols-3 gap-2">{Object.entries({ component_size: e.component_size, component_fraud_ratio: prob(e.component_fraud_ratio), community_fraud_rate: prob(e.community_fraud_rate), hops_to_known_fraud: hops(e.hops_to_known_fraud), known_fraud_neighbors_1hop: e.known_fraud_neighbors_1hop, known_fraud_neighbors_2hop: e.known_fraud_neighbors_2hop, pagerank: sig4(e.pagerank), in_degree: e.in_degree, embedding_similarity_to_fraud: signed(e.embedding_similarity_to_fraud) }).map(([k, v]) => <Field key={k} name={k} value={v} />)}</div>
    <p className="break-all font-mono text-text-muted">component_id {e.component_id ?? "—"}, community_id {e.community_id ?? "—"}, snapshot_id {e.snapshot_id}, as_of_time {e.as_of_time}</p>
  </>}<button type="button" className="btn" onClick={onOpenGraph}>Open in Graph</button></Card>;
}
