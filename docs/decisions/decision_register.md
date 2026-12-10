# Decision register

## A.1 Decision register (template, pre-filled with recommended defaults)

> Copy to `docs/decisions/decision_register.md`. Columns: ID · Decision · Options · **Recommended default** · Decided in · Status · Rationale/Evidence · Course concept. If your earlier Appendix A differs, **keep yours** and only add missing IDs (D-06, D-07, D-09, D-11, D-12, D-15, D-16, D-19 were defined in this continuation).

| ID | Decision | Options | Recommended default | Module | Course concept |
|---|---|---|---|---|---|
| D-01 | Fusion model scope | one per dataset / joint | one per dataset | M5 | S1–2 decomposition |
| D-02 | PaySim subset loaded in Neo4j | all / TRANSFER+CASH_OUT / sampled window (keep all fraud) | TRANSFER+CASH_OUT, memory-driven | M3 | S3 least privilege/bounds |
| D-03 | Label delay | e.g., 3 / 7 / 14 days (sim.) | one value + sensitivity of 2 others | M1 | — |
| D-04 | IEEE-CIS `uid` proxy definition | card1+addr1+day-offset variants | decided after purity study | M1 | — |
| D-05 | LLM provider/model | hosted / local | hosted free-tier or key from lab; FakeLLM for tests | M6 | S3 function calling |
| D-06 | Orchestration framework | LangGraph / CrewAI / AutoGen | LangGraph | M7 | S5 supervisor |
| D-07 | Case memory store | SQLite / Postgres / Neo4j / both | SQL truth + optional Neo4j index | M8 | S3 stateless LLM |
| D-08 | Guard band ε | % of best cost / currency margin | margin relative to best expected cost, tuned on validation | M5 | S5 form vs meaning |
| D-09 | Code as Action | in / out | out if late; justification file anyway | M9 | S5 Code as Action |
| D-10 | MCP servers | in / out | optional; allow-listed, read-only | M9 | S4 |
| D-11 | Similar-case retrieval | feature kNN / graph / embeddings | feature kNN + graph neighborhood | M8 | S5 sealed contexts |
| D-12 | Retraining cadence/window | weekly sim. / rolling vs expanding | rolling window, champion/challenger | M8 | S1–2 external signal |
| D-13 | Graph snapshot cadence | days (IEEE) / `step` ranges (PaySim) | decided in M3 from load time | M3 | — |
| D-14 | Plan-retry maximum | 1–3 | 2, then fallback plan | M7 | S3 loops, S5 ValidationError feedback |
| D-15 | Dashboard stack | Streamlit / other | Streamlit | M11 | S1–2 trace visible |
| D-16 | Tracing backend | own JSONL / Langfuse / LangSmith / OTel | own JSONL (+ optional hosted) | M0 | S3 observability |
| D-17 | Mesh variant | build / not | not built (justify); if built, guarded | M7 | S5 topologies |
| D-18 | Reflection pass | none / one bounded / multi | one bounded, external checker | M7 | S1–2 reflection |
| D-19 | LLM evaluation sampling | full / stratified + reweight / gray-zone only | stratified + importance weights | M10 | S1–2 cost law |
