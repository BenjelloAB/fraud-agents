# A5: LLM arbiter vs deterministic rule

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.

```json
{
 "ieee": {
  "reference": "rule_policy",
  "systems": {
   "llm_arbiter": {
    "n": 700,
    "n_errors": 0,
    "estimated_population": 88581.0,
    "weighted_expected_cost_per_case": 1.7843671837400046,
    "weighted_expected_cost_total": 158061.02950287334,
    "weighted_alert_rate": 0.4590271427657549,
    "weighted_fpr_legit": 0.44000081873260194,
    "weighted_recall": 0.9866666666666666,
    "weighted_tokens_per_1k_cases": 774130.7579127202,
    "weighted_llm_calls_per_case": 1.3103268947818005,
    "weighted_llm_cost_per_1k_cases": 0.0,
    "latency_ms_p50": 210.19246625110137,
    "latency_ms_p95": 269.32443549595905,
    "degraded_rate": 0.0,
    "human_escalation_rate": 0.14524653518625139,
    "backtrack_rate": 0.0,
    "faithfulness": {
     "R1": 1.0,
     "R2": 1.0,
     "R3": 1.0,
     "R4": 1.0,
     "R5": 1.0,
     "score": 1.0
    },
    "override_rate": 0.0,
    "action_agreement_with_ref": 1.0,
    "delta_cost_vs_ref": {
     "delta": 0.0,
     "ci95": [
      0.0,
      0.0
     ],
     "excludes_zero": false,
     "n_boot_valid": 500,
     "n_blocks": 1
    },
    "delta_alert_rate_vs_ref": {
     "delta": 0.0,
     "ci95": [
      0.0,
      0.0
     ],
     "excludes_zero": false,
     "n_boot_valid": 500,
     "n_blocks": 1
    }
   },
   "rule_policy": {
    "n": 700,
    "n_errors": 0,
    "estimated_population": 88581.0,
    "weighted_expected_cost_per_case": 1.7843671837400046,
    "weighted_expected_cost_total": 158061.02950287334,
    "weighted_alert_rate": 0.4590271427657549,
    "weighted_fpr_legit": 0.44000081873260194,
    "weighted_recall": 0.9866666666666666,
    "weighted_tokens_per_1k_cases": 0.0,
    "weighted_llm_calls_per_case": 0.0,
    "weighted_llm_cost_per_1k_cases": 0.0,
    "latency_ms_p50": 0.0,
    "latency_ms_p95": 0.0,
    "degraded_rate": 0.0,
    "human_escalation_rate": 0.14524653518625139,
    "backtrack_rate": 0.0,
    "faithfulness": null,
    "override_rate": 0.0
   }
  },
  "note": "rule_policy = deterministic argmin of expected cost from the SAME p_fraud (reference for A5)."
 },
 "paysim_with_balances": {
  "reference": "rule_policy",
  "systems": {
   "llm_arbiter": {
    "n": 700,
    "n_errors": 0,
    "estimated_population": 955744.0000000001,
    "weighted_expected_cost_per_case": 29.48585033743987,
    "weighted_expected_cost_total": 28180924.544906136,
    "weighted_alert_rate": 1.0,
    "weighted_fpr_legit": 1.0,
    "weighted_recall": 1.0,
    "weighted_tokens_per_1k_cases": 1049999.9999999998,
    "weighted_llm_calls_per_case": 2.0,
    "weighted_llm_cost_per_1k_cases": 0.0,
    "latency_ms_p50": 238.74525670164832,
    "latency_ms_p95": 280.1836482187786,
    "degraded_rate": 0.0,
    "human_escalation_rate": 0.9974825127509738,
    "backtrack_rate": 0.0,
    "faithfulness": {
     "R1": 1.0,
     "R2": 1.0,
     "R3": 1.0,
     "R4": 1.0,
     "R5": 1.0,
     "score": 1.0
    },
    "override_rate": 0.0,
    "action_agreement_with_ref": 1.0,
    "delta_cost_vs_ref": {
     "delta": 0.0,
     "ci95": [
      0.0,
      0.0
     ],
     "excludes_zero": false,
     "n_boot_valid": 500,
     "n_blocks": 1
    },
    "delta_alert_rate_vs_ref": {
     "delta": 0.0,
     "ci95": [
      0.0,
      0.0
     ],
     "excludes_zero": false,
     "n_boot_valid": 500,
     "n_blocks": 1
    }
   },
   "rule_policy": {
    "n": 700,
    "n_errors": 0,
    "estimated_population": 955744.0000000001,
    "weighted_expected_cost_per_case": 29.48585033743987,
    "weighted_expected_cost_total": 28180924.544906136,
    "weighted_alert_rate": 1.0,
    "weighted_fpr_legit": 1.0,
    "weighted_recall": 1.0,
    "weighted_tokens_per_1k_cases": 0.0,
    "weighted_llm_calls_per_case": 0.0,
    "weighted_llm_cost_per_1k_cases": 0.0,
    "latency_ms_p50": 0.0,
    "latency_ms_p95": 0.0,
    "degraded_rate": 0.0,
    "human_escalation_rate": 0.9974825127509738,
    "backtrack_rate": 0.0,
    "faithfulness": null,
    "override_rate": 0.0
   }
  },
  "note": "rule_policy = deterministic argmin of expected cost from the SAME p_fraud (reference for A5)."
 },
 "paysim_without_balances": {
  "reference": "rule_policy",
  "systems": {
   "llm_arbiter": {
    "n": 700,
    "n_errors": 0,
    "estimated_population": 955744.0000000001,
    "weighted_expected_cost_per_case": 30.521559061962908,
    "weighted_expected_cost_total": 29170796.94411668,
    "weighted_alert_rate": 0.6512585064619816,
    "weighted_fpr_legit": 0.6499998003643875,
    "weighted_recall": 0.9500000000000001,
    "weighted_tokens_per_1k_cases": 679219.5804176292,
    "weighted_llm_calls_per_case": 1.073048951044073,
    "weighted_llm_cost_per_1k_cases": 0.0,
    "latency_ms_p50": 142.81878290587116,
    "latency_ms_p95": 250.2770751872148,
    "degraded_rate": 0.0,
    "human_escalation_rate": 0.6512445208479817,
    "backtrack_rate": 0.0,
    "faithfulness": {
     "R1": 1.0,
     "R2": 1.0,
     "R3": 1.0,
     "R4": 1.0,
     "R5": 1.0,
     "score": 1.0
    },
    "override_rate": 0.0,
    "action_agreement_with_ref": 1.0,
    "delta_cost_vs_ref": {
     "delta": 0.0,
     "ci95": [
      0.0,
      0.0
     ],
     "excludes_zero": false,
     "n_boot_valid": 500,
     "n_blocks": 1
    },
    "delta_alert_rate_vs_ref": {
     "delta": 0.0,
     "ci95": [
      0.0,
      0.0
     ],
     "excludes_zero": false,
     "n_boot_valid": 500,
     "n_blocks": 1
    }
   },
   "rule_policy": {
    "n": 700,
    "n_errors": 0,
    "estimated_population": 955744.0000000001,
    "weighted_expected_cost_per_case": 30.521559061962908,
    "weighted_expected_cost_total": 29170796.94411668,
    "weighted_alert_rate": 0.6512585064619816,
    "weighted_fpr_legit": 0.6499998003643875,
    "weighted_recall": 0.9500000000000001,
    "weighted_tokens_per_1k_cases": 0.0,
    "weighted_llm_calls_per_case": 0.0,
    "weighted_llm_cost_per_1k_cases": 0.0,
    "latency_ms_p50": 0.0,
    "latency_ms_p95": 0.0,
    "degraded_rate": 0.0,
    "human_escalation_rate": 0.6512445208479817,
    "backtra
```
