# A8: sensitivity

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.

```json
{
 "ieee": {
  "cost_sensitivity": [
   {
    "parameter": "fn_amount_multiplier",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 1.6714831410022843,
    "reoptimised_rule_cost_per_case": 1.2904388054557976
   },
   {
    "parameter": "fn_amount_multiplier",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 1.7843671837400046,
    "reoptimised_rule_cost_per_case": 1.7843671837400046
   },
   {
    "parameter": "fn_amount_multiplier",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 2.010135269215445,
    "reoptimised_rule_cost_per_case": 2.3709976667336488
   },
   {
    "parameter": "hold_friction_cost",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 1.5961509748464493,
    "reoptimised_rule_cost_per_case": 1.646102955257975
   },
   {
    "parameter": "hold_friction_cost",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 1.7843671837400046,
    "reoptimised_rule_cost_per_case": 1.7843671837400046
   },
   {
    "parameter": "hold_friction_cost",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 2.1607996015271147,
    "reoptimised_rule_cost_per_case": 1.9476249514761255
   },
   {
    "parameter": "block_friction_cost",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 1.6251068457442717,
    "reoptimised_rule_cost_per_case": 1.7161072590627786
   },
   {
    "parameter": "block_friction_cost",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 1.7843671837400046,
    "reoptimised_rule_cost_per_case": 1.7843671837400046
   },
   {
    "parameter": "block_friction_cost",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 2.10288785973147,
    "reoptimised_rule_cost_per_case": 1.8519554547612544
   },
   {
    "parameter": "chargeback_fee",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 1.7607872681824923,
    "reoptimised_rule_cost_per_case": 1.7440159360627374
   },
   {
    "parameter": "chargeback_fee",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 1.7843671837400046,
    "reoptimised_rule_cost_per_case": 1.7843671837400046
   },
   {
    "parameter": "chargeback_fee",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 1.8315270148550291,
    "reoptimised_rule_cost_per_case": 1.8986049682904915
   }
  ],
  "label_delay_sensitivity": {
   "status": "skipped",
   "reason": "needs snapshots/memory rebuilt for 3d/7d/14d (IEEE) and 24/72/168 (PaySim)"
  }
 },
 "paysim_with_balances": {
  "cost_sensitivity": [
   {
    "parameter": "fn_amount_multiplier",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 29.485850337439874,
    "reoptimised_rule_cost_per_case": 29.189597930937715
   },
   {
    "parameter": "fn_amount_multiplier",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 29.485850337439874,
    "reoptimised_rule_cost_per_case": 29.485850337439874
   },
   {
    "parameter": "fn_amount_multiplier",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 29.485850337439874,
    "reoptimised_rule_cost_per_case": 29.683547982862915
   },
   {
    "parameter": "hold_friction_cost",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 29.40618582476702,
    "reoptimised_rule_cost_per_case": 29.30162615188391
   },
   {
    "parameter": "hold_friction_cost",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 29.485850337439874,
    "reoptimised_rule_cost_per_case": 29.485850337439874
   },
   {
    "parameter": "hold_friction_cost",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 29.645179362785573,
    "reoptimised_rule_cost_per_case": 29.73480193954253
   },
   {
    "parameter": "block_friction_cost",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 17.318366942304774,
    "reoptimised_rule_cost_per_case": 17.40798951906173
   },
   {
    "parameter": "block_friction_cost",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 29.485850337439874,
    "reoptimised_rule_cost_per_case": 29.485850337439874
   },
   {
    "parameter": "block_friction_cost",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 53.82081712771007,
    "reoptimised_rule_cost_per_case": 52.984339744645155
   },
   {
    "parameter": "chargeback_fee",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 29.485762927352376,
    "reoptimised_rule_cost_per_case": 29.485762927352376
   },
   {
    "parameter": "chargeback_fee",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 29.485850337439874,
    "reoptimised_rule_cost_per_case": 29.485850337439874
   },
   {
    "parameter": "chargeback_fee",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 29.486025157614872,
    "reoptimised_rule_cost_per_case": 29.485871315860873
   }
  ],
  "label_delay_sensitivity": {
   "status": "skipped",
   "reason": "needs snapshots/memory rebuilt for 3d/7d/14d (IEEE) and 24/72/168 (PaySim)"
  }
 },
 "paysim_without_balances": {
  "cost_sensitivity": [
   {
    "parameter": "fn_amount_multiplier",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 22.12655948269098,
    "reoptimised_rule_cost_per_case": 32.44401722088587
   },
   {
    "parameter": "fn_amount_multiplier",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 30.521559061962908,
    "reoptimised_rule_cost_per_case": 30.521559061962908
   },
   {
    "parameter": "fn_amount_multiplier",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 47.31155822050677,
    "reoptimised_rule_cost_per_case": 34.78477089604191
   },
   {
    "parameter": "hold_friction_cost",
    "multiplier": 0.5,
    "observed_actions_cost_per_case": 29.177223716933277,
    "reoptimised_rule_cost_per_case": 34.5302770973364
   },
   {
    "parameter": "hold_friction_cost",
    "multiplier": 1.0,
    "observed_actions_cost_per_case": 30.521559061962908,
    "reoptimised_rule_cost_per_case": 30.521559061962908
   },
   {
    "parameter": "hold_friction_cost",
    "multiplier": 2.0,
    "observed_actions_cost_per_case": 33
```
