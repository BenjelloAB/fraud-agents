# System-level summary (weighted, stratified N=1000/dataset)

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.

| tag | n | weighted_expected_cost_per_case | weighted_alert_rate | weighted_fpr_legit | weighted_tokens_per_1k_cases | latency_ms_p50 | latency_ms_p95 | degraded_rate |
|---|---|---|---|---|---|---|---|---|
| ieee | 700 | 1.784 | 0.459 | 0.44 | 7.741e+05 | 210.2 | 269.3 | 0 |
| paysim_with_balances | 700 | 29.49 | 1 | 1 | 1.05e+06 | 238.7 | 280.2 | 0 |
| paysim_without_balances | 700 | 30.52 | 0.6513 | 0.65 | 6.792e+05 | 142.8 | 250.3 | 0 |
