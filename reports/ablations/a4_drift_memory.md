# A4: drift memory (frozen vs memory_only vs memory_plus_retrain)

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.


## paysim (synthetic drift, onset=378)

| system | time_to_detect | T0_recall_at_90_precision | T1_recall_at_90_precision | T2_recall_at_90_precision |
|---|---|---|---|---|
| frozen | n/a | n/a | 0.06684 | 0.06961 |
| memory_only | n/a | n/a | 0.06713 | 0.07082 |
| memory_plus_retrain | n/a | n/a | 0.06713 | 0.07082 |

## ieee (synthetic drift, onset=14901898)

| system | time_to_detect | T0_recall_at_90_precision | T1_recall_at_90_precision | T2_recall_at_90_precision |
|---|---|---|---|---|
| frozen | n/a | 0.219 | 0.2401 | 0.06916 |
| memory_only | n/a | 0.219 | 0.2401 | 0.06916 |
| memory_plus_retrain | n/a | 0.219 | 0.02632 | 0.0243 |
