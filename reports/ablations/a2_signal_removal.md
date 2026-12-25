# A2: signal removal

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.

```json
{
 "ieee": {
  "reference": "full",
  "systems": {
   "full": {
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
    "pr_auc_of_p_fraud": 0.5721406471440876
   },
   "minus_behavior_evidence": {
    "n": 700,
    "n_errors": 0,
    "estimated_population": 88581.0,
    "weighted_expected_cost_per_case": 1.92000599953233,
    "weighted_expected_cost_total": 170076.05144457333,
    "weighted_alert_rate": 0.5411846784299116,
    "weighted_fpr_legit": 0.5250007017708016,
    "weighted_recall": 0.9899999999999999,
    "weighted_tokens_per_1k_cases": 1050000.0,
    "weighted_llm_calls_per_case": 2.0,
    "weighted_llm_cost_per_1k_cases": 0.0,
    "latency_ms_p50": 240.47353997565153,
    "latency_ms_p95": 279.7426505429182,
    "degraded_rate": 0.0,
    "human_escalation_rate": 0.14972447063516253,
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
    "action_agreement_with_ref": 0.8676107743195494,
    "delta_cost_vs_ref": {
     "delta": 0.1356388157923254,
     "ci95": [
      0.1356388157923254,
      0.1356388157923254
     ],
     "excludes_zero": true,
     "n_boot_valid": 500,
     "n_blocks": 1
    },
    "delta_alert_rate_vs_ref": {
     "delta": 0.08215753566415668,
     "ci95": [
      0.08215753566415668,
      0.08215753566415668
     ],
     "excludes_zero": true,
     "n_boot_valid": 500,
     "n_blocks": 1
    },
    "pr_auc_of_p_fraud": 0.5809886130405729,
    "delta_pr_auc": 0.008847965896485288
   },
   "minus_graph_evidence": {
    "n": 700,
    "n_errors": 0,
    "estimated_population": 88581.0,
    "weighted_expected_cost_per_case": 2.1913108724384838,
    "weighted_expected_cost_total": 194108.50839147333,
    "weighted_alert_rate": 0.6224140993365771,
    "weighted_fpr_legit": 0.6100005848090014,
    "weighted_recall": 0.9666666666666665,
    "weighted_tokens_per_1k_cases": 650000.0,
    "weighted_llm_calls_per_case": 1.0,
    "weighted_llm_cost_per_1k_cases": 0.0,
    "latency_ms_p50": 138.43873893994464,
    "latency_ms_p95": 177.9093054854635,
    "degraded_rate": 0.0,
    "human_escalation_rate": 0.14738104108104447,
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
    "action_agreement_with_ref": 0.8044780483399375,
    "delta_cost_vs_ref": {
     "delta": 0.4069436886984792,
     "ci95": [
      0.4069436886984792,
      0.4069436886984792
     ],
     "excludes_zero": true,
     "n_boot_valid": 500,
     "n_blocks": 1
    },
    "delta_alert_rate_vs_ref": {
     "delta": 0.1633869565708222,
     "ci95": [
      0.1633869565708222,
      0.1633869565708222
     ],
     "excludes_zero": true,
     "n_boot_valid": 500,
     "n_blocks": 1
    },
    "pr_auc_of_p_fraud": 0.4563592868237759,
    "delta_pr_auc": -0.11578136032031172
   },
   "minus_risk_evaluator": {
    "n": 700,
    "n_errors": 0,
    "estimated_population": 88581.0,
    "weighted_expected_cost_per_case": 3.909509586502749,
    "weighted_expected_cost_total": 346308.268682,
    "weighted_alert_rate": 0.03844661947821768,
    "weighted_fpr_legit": 0.02000035088540083,
    "weighted_recall": 0.5499999999999998,
    "weighted_tokens_per_1k_cases": 774130.7579127202,
    "weighted_llm_calls_per_case": 1.3103268947818005,
    "weighted_llm_cost_per_1k_cases": 0.0,
    "latency_ms_p50": 210.19246625110137,
    "latency_ms_p95": 269.32443549595905,
    "degraded_rate": 0.0,
    "human_escalation_rate": 0.03844661947821768,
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
    "action_agreement_with_ref": 0.5443140176787348,
    "delta_cost_vs_ref": {
     "delta": 2.1251424027627444,
     "ci95": [
      2.1251424027627444,
      2.1251424027627444
     ],
     "excludes_zero": true,
     "n_boot_valid": 500,
     "n_blocks": 1
    },
    "delta_alert_rate_vs_ref": {
     "delta": -0.4205805232875372,
     "ci95": [
      -0.4205805232875372,
      -0.4205805232875372
     ],
     "excludes_zero": true,
     "n_boot_valid": 500,
     "n_blocks": 1
    },
    "pr_auc_of_p_fraud": 0.5721406471440876,
    "delta_pr_auc": 0.0
   }
  }
 },
 "paysim_with_balances": {
  "reference": "full",
  "systems": {
   "full": {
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
    "pr_auc_of_
```
