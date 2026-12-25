# Model-level summary

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.

Consolidates the test metrics each module computed ONCE with validation thresholds (the test set is not re-scored here).

| file | pr_auc | recall_at_90_precision | recall_at_1pct_fpr | alert_rate | fpr_legit | expected_cost | brier | new_entities_pr_auc |
|---|---|---|---|---|---|---|---|---|
| m1_baseline_ieee.json | 0.4956 | 0.2961 | 0.4402 | 0.1838 | 0.1621 | 1.63e+05 | 0.02298 | 0.5009 |
| m1_baseline_paysim_with_balances.json | 0.9995 | 0.9995 | 0.9995 | 0.004194 | 0 | 7.529e+05 | 2.093e-06 | 0.9995 |
| m1_baseline_paysim_without_balances.json | 0.2875 | 0.2289 | 0.5125 | 0.4266 | 0.4242 | 2.02e+06 | 0.003956 | 0.2868 |
| m1_columns.json | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| m1_paysim_isflaggedfraud_rule.json | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| m2_behavior_ieee.json | 0.4937 | 0.2854 | 0.3925 | 0.1906 | 0.1691 | 1.63e+05 | 0.02297 | 0.5129 |
| m2_behavior_paysim_with_balances.json | 0.9995 | 0.9995 | 0.9995 | 0.004194 | 0 | 7.529e+05 | 2.093e-06 | 0.9995 |
| m2_behavior_paysim_without_balances.json | 0.4088 | 0.4015 | 0.7384 | 0.3561 | 0.3534 | 1.691e+06 | 0.003399 | 0.4081 |
| m5_fusion_ieee.json | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| m5_fusion_paysim_with_balances.json | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| m5_fusion_paysim_without_balances.json | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
