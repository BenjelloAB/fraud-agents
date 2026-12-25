# A7: fixed tools vs Code-as-Action

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.

Accuracy: fixed 7/10, code 10/10. Median latency (ms): {'fixed': 1.36, 'code': 3213.0}.

No live LLM: llm_calls/tokens are protocol estimates; code latency includes container start-up; analytics only, never a Decision.
