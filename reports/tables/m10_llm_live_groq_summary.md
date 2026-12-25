# Live LLM Evaluation Subset (`llm_mode=live`, Groq)

- **Provider / Model:** Groq / `openai/gpt-oss-120b`
- **Dataset:** IEEE-CIS stratified subset (`n=30`, distinct from full `llm_mode=fake` `N=700/tag`)
- **Schema validated:** `Plan`

| Metric | Value |
| :--- | :--- |
| Schema Validity Rate | 30/30 (100.0%) |
| Errors / HTTP 429s | 0 / 0 |
| Latency (p50 / p95) | 882.4 ms / 1237.5 ms |
| Tokens (in / out total) | 14060 / 18597 |
| Action agreement vs. fake/rule | None |
