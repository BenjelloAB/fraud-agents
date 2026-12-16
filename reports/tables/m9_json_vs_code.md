# M9: fixed JSON unit tools vs Code-as-Action

Data: paysim.parquet (first 10k TRANSFER/CASH_OUT, synthetic dataset). Sandbox backend: **docker**.

> No live LLM was called. `llm_calls` and `tokens` are protocol/estimated values (tokens ~ chars/4); `latency_ms` and `accuracy` are measured. Code snippets are scripted.

| # | Question | Fixed: supported | Fixed: correct | Fixed: tool_calls | Fixed: llm_calls | Fixed: latency_ms | Code: correct | Code: tool_calls | Code: llm_calls | Code: latency_ms | Code: tokens (est.) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | How many transactions are in the extract? | yes | yes | 1 | 2 | 0.01 | yes | 1 | 1 | 3237 | 194 |
| 2 | How many transactions are fraud? | yes | yes | 1 | 2 | 39.60 | yes | 1 | 1 | 3196 | 195 |
| 3 | What is the fraud rate? | yes | yes | 2 | 2 | 4.78 | yes | 1 | 1 | 3120 | 194 |
| 4 | What is the mean amount of fraud transactions? | yes | yes | 1 | 2 | 2.36 | yes | 1 | 1 | 3506 | 203 |
| 5 | What is the total TRANSFER amount? | yes | yes | 1 | 2 | 3.93 | yes | 1 | 1 | 3322 | 202 |
| 6 | What is the maximum amount? | yes | yes | 1 | 2 | 0.35 | yes | 1 | 1 | 2789 | 195 |
| 7 | How many distinct origin accounts? | no | no | 0 | 2 | 0.00 | yes | 1 | 1 | 2827 | 195 |
| 8 | How many fraud CASH_OUT transactions? | yes | yes | 1 | 2 | 15.46 | yes | 1 | 1 | 3188 | 204 |
| 9 | What is the 95th percentile of amount? | no | no | 0 | 2 | 0.00 | yes | 1 | 1 | 3229 | 200 |
| 10 | What share of the top-1% amounts is fraud? | no | no | 0 | 2 | 0.00 | yes | 1 | 1 | 3301 | 211 |

**Accuracy:** fixed tools 7/10, Code-as-Action 10/10.
**Median latency:** fixed 1.36 ms, code 3213 ms (code includes process/container start-up).

**Reading:** fixed tools are faster and safer for the questions they cover; Code-as-Action covers composite analytics (distinct counts, quantiles, conditional shares) at the cost of a sandbox. It is analytics only and never emits a `Decision`.
