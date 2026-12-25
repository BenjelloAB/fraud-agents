# A6: guard band on/off

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.

```json
{
 "ieee": {
  "n": 700,
  "n_adversarial": 0,
  "out_of_band_rate_guard_off": 0.5757142857142857,
  "out_of_band_rate_guard_on": 0.0,
  "reading": "The guard band bounds the ACTION (form), not the MEANING of the justification text: faithfulness (R1-R5) must be reported separately."
 },
 "paysim_with_balances": {
  "n": 700,
  "n_adversarial": 0,
  "out_of_band_rate_guard_off": 1.0,
  "out_of_band_rate_guard_on": 0.0,
  "reading": "The guard band bounds the ACTION (form), not the MEANING of the justification text: faithfulness (R1-R5) must be reported separately."
 },
 "paysim_without_balances": {
  "n": 700,
  "n_adversarial": 0,
  "out_of_band_rate_guard_off": 0.76,
  "out_of_band_rate_guard_on": 0.0,
  "reading": "The guard band bounds the ACTION (form), not the MEANING of the justification text: faithfulness (R1-R5) must be reported separately."
 }
}
```
