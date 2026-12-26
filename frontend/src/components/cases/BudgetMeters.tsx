import { Gauge } from "@/components/atoms";
export function BudgetMeters({ llmCalls, totalTokens, backtracks, limits = { max_llm_calls: 5, max_tokens: 4000, max_backtracks: 1 } }: { llmCalls: number; totalTokens: number; backtracks: number; limits?: { max_llm_calls: number; max_tokens: number; max_backtracks: number } }) {
  return <div>{([["LLM calls", llmCalls, limits.max_llm_calls], ["Tokens", totalTokens, limits.max_tokens], ["Backtracks", backtracks, limits.max_backtracks]] as const).map(([l, v, m]) => <div key={l}><span className="tabular-nums">{l} {v} / {m}</span><Gauge value={v} max={m} label={l} /></div>)}</div>;
}
