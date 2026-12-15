# M9 justification: why MCP and Code-as-Action, and what we do not claim

**Concepts:** [Session 4: MCP], [Session 3/5: Code-as-Action], [Session 1-2: tools compute, LLM does not decide actions].

## Why keep M9 (optional module)
- MCP shows the m x n -> m + n integration idea and, more importantly, the trust model: pinned tool hashes, allow-lists, server-side clamps.
- Code-as-Action covers analytic questions fixed unit tools cannot (distinct counts, quantiles, conditional shares) and lets us measure the cost of that flexibility.

## What the benchmark shows (`reports/tables/m9_json_vs_code.md`)
10 analytic questions on a <= 10k-row extract. Accuracy and latency are **measured**; `llm_calls` and `tokens` are **protocol/estimated** because no live LLM was called and the code snippets are scripted. Do not quote the latter as measurements until the benchmark is rerun with a real model.
Expected pattern: fixed tools are faster and safer on the questions they cover; Code-as-Action answers all 10 but pays process/container start-up and needs the sandbox.

## What we do not claim
- The fallback backend is not isolation. Only the Docker backend is the security boundary.
- Code-as-Action is not used on the decision path. The Arbiter keeps the closed tool list and guard band (Golden Rules 1, 6, 9).
- Not retained in the core system: MCP/Code-as-Action are optional and feed Ablation A7 only.
