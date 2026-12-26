import { ProvenanceBadge } from "@/components/atoms";
import { latency } from "@/lib/format";
import { Table, Tags, type J } from "./parts";
const K = ["weighted_expected_cost_per_case", "weighted_alert_rate", "weighted_fpr_legit", "weighted_recall", "weighted_tokens_per_1k_cases", "weighted_llm_calls_per_case", "human_escalation_rate", "backtrack_rate", "degraded_rate"];
export function SystemSummaryTable({ rows, llmMode }: { rows: J[]; llmMode: "fake" | "cached" | "live" }) {
  return <>
    <Table cols={["tag", "n", ...K.map((k) => k === "weighted_tokens_per_1k_cases" ? `Tokens per 1k cases (estimated, ${llmMode} LLM)` : k), "p50", "p95", "Notes"]}
      rows={rows.map((r) => [r.tag, r.n, ...K.map((k) => r[k]), latency(r.latency_ms_p50), latency(r.latency_ms_p95),
        <span key={r.tag}>{llmMode !== "cached" && <ProvenanceBadge kind={llmMode === "fake" ? "FAKE_LLM" : "LIVE_LLM"} />}<Tags name={r.tag} />
          {r.weighted_alert_rate >= 0.95 && " ⚠ Alerts on nearly every case. Check the cost matrix and the leak warning before reading this as performance."}</span>])} />
    <p>Weighted estimates from a stratified sample, n per tag as listed. Costs are in cost units under the assumptions in <code>configs/cost_matrix.yaml</code>.</p>
  </>;
}
