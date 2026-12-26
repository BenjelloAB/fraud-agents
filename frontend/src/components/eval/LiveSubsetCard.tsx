import { MetricTile, ProvenanceBadge } from "@/components/atoms";
import { latency, percent, tokens } from "@/lib/format";
import type { J } from "./parts";
export function LiveSubsetCard({ data: d }: { data: J }) {
  const rate = d.n_cases ? `${d.n_valid_json} / ${d.n_cases} (${percent(d.n_valid_json / d.n_cases)})` : null;
  return <section className="space-y-3">
    <h2>Live LLM check (subset)</h2>
    <p><ProvenanceBadge kind="LIVE_LLM" /> {d.provider} {d.model}, schema: {d.schema}, dataset {d.dataset}, n = {d.n_cases ?? "—"}</p>
    <div className="grid gap-3 md:grid-cols-4">
      <MetricTile label="Schema validity" value={rate} />
      <MetricTile label="Errors" value={d.n_errors ?? null} />
      <MetricTile label="Rate limited (429)" value={d.n_rate_limit_429 ?? null} />
      <MetricTile label="Latency p50" value={latency(d.latency_ms_p50)} />
      <MetricTile label="Latency p95" value={latency(d.latency_ms_p95)} />
      <MetricTile label="Tokens in" value={tokens(d.tokens_in_total)} />
      <MetricTile label="Tokens out" value={tokens(d.tokens_out_total)} />
      <MetricTile label="Agreement with fake LLM" value={d.action_agreement_vs_fake_rate ?? null} hint={d.action_agreement_vs_fake_rate == null ? "Not measured: 0 cases overlap with the fake-LLM run." : undefined} />
    </div>
    <p>This checks that a real model can produce a valid Plan. It does not measure decision quality and is not comparable with the fake-LLM benchmark (n = 700 per tag).</p>
  </section>;
}
