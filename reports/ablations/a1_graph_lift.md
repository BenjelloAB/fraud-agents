# Ablation A1 - graph lift (test set, thresholds fixed on val, 95% block-bootstrap CI)


## ieee

| variant | pr_auc | recall@p90 | recall@1%fpr | fpr_legit | expected_cost | brier |
|---|---|---|---|---|---|---|
| a_tabular_baseline | 0.508 [0.468, 0.545] | 0.296 [0.260, 0.334] | 0.440 [0.409, 0.469] | 0.1598 | 163301 | 0.023 [0.021, 0.025] |
| b_plus_behavioral | 0.507 [0.466, 0.546] | 0.289 [0.255, 0.326] | 0.431 [0.402, 0.462] | 0.1591 | 165297 | 0.023 [0.021, 0.025] |
| c_plus_graph | 0.631 [0.594, 0.666] | 0.408 [0.375, 0.445] | 0.576 [0.546, 0.609] | 0.1252 | 118201 | 0.019 [0.018, 0.021] |
| d_plus_behavioral_plus_graph | 0.637 [0.600, 0.674] | 0.428 [0.394, 0.466] | 0.584 [0.553, 0.614] | 0.1390 | 115653 | 0.019 [0.018, 0.020] |

| variant | slice | n | pr_auc | recall@p90 | recall@1%fpr |
|---|---|---|---|---|---|
| a_tabular_baseline | new_entities_only | 58442 | 0.513 | 0.321 | 0.463 |
| a_tabular_baseline | known_entities | 30139 | 0.559 | 0.172 | 0.323 |
| b_plus_behavioral | new_entities_only | 58442 | 0.523 | 0.316 | 0.466 |
| b_plus_behavioral | known_entities | 30139 | 0.497 | 0.153 | 0.256 |
| c_plus_graph | new_entities_only | 58442 | 0.588 | 0.353 | 0.524 |
| c_plus_graph | known_entities | 30139 | 0.834 | 0.685 | 0.840 |
| d_plus_behavioral_plus_graph | new_entities_only | 58442 | 0.591 | 0.375 | 0.533 |
| d_plus_behavioral_plus_graph | known_entities | 30139 | 0.850 | 0.695 | 0.840 |

## paysim_without_balances

| variant | pr_auc | recall@p90 | recall@1%fpr | fpr_legit | expected_cost | brier |
|---|---|---|---|---|---|---|
| a_tabular_baseline | 0.231 [0.199, 0.300] | 0.324 [0.300, 0.343] | 0.517 [0.498, 0.534] | 0.9957 | 2163435 | 0.011 [0.006, 0.033] |
| b_plus_behavioral | 0.443 [0.402, 0.505] | 0.411 [0.387, 0.428] | 0.664 [0.655, 0.674] | 0.8340 | 1684945 | 0.008 [0.004, 0.023] |
| c_plus_graph | 0.448 [0.412, 0.499] | 0.383 [0.360, 0.400] | 0.559 [0.543, 0.577] | 0.8373 | 3623089 | 0.008 [0.004, 0.022] |
| d_plus_behavioral_plus_graph | 0.430 [0.381, 0.500] | 0.397 [0.376, 0.413] | 0.631 [0.621, 0.642] | 0.8422 | 1701445 | 0.008 [0.004, 0.022] |

| variant | slice | n | pr_auc | recall@p90 | recall@1%fpr |
|---|---|---|---|---|---|
| a_tabular_baseline | new_entities_only | 407706 | 0.231 | 0.324 | 0.517 |
| a_tabular_baseline | known_entities | 371 | 0.310 | 0.286 | 0.571 |
| b_plus_behavioral | new_entities_only | 407706 | 0.442 | 0.411 | 0.663 |
| b_plus_behavioral | known_entities | 371 | 0.662 | 0.429 | 0.857 |
| c_plus_graph | new_entities_only | 407706 | 0.448 | 0.383 | 0.560 |
| c_plus_graph | known_entities | 371 | 0.411 | 0.286 | 0.429 |
| d_plus_behavioral_plus_graph | new_entities_only | 407706 | 0.429 | 0.397 | 0.631 |
| d_plus_behavioral_plus_graph | known_entities | 371 | 0.686 | 0.429 | 0.714 |

## paysim_with_balances

| variant | pr_auc | recall@p90 | recall@1%fpr | fpr_legit | expected_cost | brier |
|---|---|---|---|---|---|---|
| a_tabular_baseline | 0.999 [0.998, 1.000] | 0.999 [0.998, 1.000] | 0.999 [0.998, 1.000] | 0.0000 | 20752984 | 0.000 [0.000, 0.000] |
| b_plus_behavioral | 0.999 [0.998, 1.000] | 1.000 [0.999, 1.000] | 1.000 [0.999, 1.000] | 0.0000 | 752954 | 0.000 [0.000, 0.000] |
| c_plus_graph | 0.999 [0.998, 1.000] | 1.000 [0.999, 1.000] | 1.000 [0.999, 1.000] | 0.0000 | 752954 | 0.000 [0.000, 0.000] |
| d_plus_behavioral_plus_graph | 0.999 [0.998, 1.000] | 1.000 [0.999, 1.000] | 1.000 [0.999, 1.000] | 0.0000 | 752954 | 0.000 [0.000, 0.000] |

| variant | slice | n | pr_auc | recall@p90 | recall@1%fpr |
|---|---|---|---|---|---|
| a_tabular_baseline | new_entities_only | 407706 | 0.999 | 0.999 | 0.999 |
| a_tabular_baseline | known_entities | 371 | 1.000 | 1.000 | 1.000 |
| b_plus_behavioral | new_entities_only | 407706 | 0.999 | 1.000 | 1.000 |
| b_plus_behavioral | known_entities | 371 | 1.000 | 1.000 | 1.000 |
| c_plus_graph | new_entities_only | 407706 | 0.999 | 1.000 | 1.000 |
| c_plus_graph | known_entities | 371 | 1.000 | 1.000 | 1.000 |
| d_plus_behavioral_plus_graph | new_entities_only | 407706 | 0.999 | 1.000 | 1.000 |
| d_plus_behavioral_plus_graph | known_entities | 371 | 1.000 | 1.000 | 1.000 |

PaySim is synthetic; with_balances is label-leaking and must never be read as real-world performance.