# A1: graph lift

`git_commit=0c63d19` `model_version=fusion_v1` `prompt_version=v1` `cost_matrix_version=v1` `seed=42` `llm_mode=fake`

> PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.


Test set, thresholds fixed on validation, 95% block-bootstrap CI (day blocks).


## ieee (real)

| variant | PR-AUC [CI] | recall@p90 | recall@1%FPR | FPR legit | cost | Brier | new/known PR-AUC | CI overlaps base |
|---|---|---|---|---|---|---|---|---|
| a_tabular_baseline | 0.508 [0.468, 0.545] | 0.296 | 0.440 | 0.160 | 163,301 | 0.0229 | 0.513 / 0.559 | - |
| b_plus_behavioral | 0.507 [0.466, 0.546] | 0.289 | 0.431 | 0.159 | 165,297 | 0.0230 | 0.523 / 0.497 | True |
| c_plus_graph | 0.631 [0.594, 0.666] | 0.408 | 0.576 | 0.125 | 118,201 | 0.0191 | 0.588 / 0.834 | False |
| d_plus_behavioral_plus_graph | 0.637 [0.600, 0.674] | 0.428 | 0.584 | 0.139 | 115,653 | 0.0188 | 0.591 / 0.850 | False |

## paysim_without_balances (synthetic)

| variant | PR-AUC [CI] | recall@p90 | recall@1%FPR | FPR legit | cost | Brier | new/known PR-AUC | CI overlaps base |
|---|---|---|---|---|---|---|---|---|
| a_tabular_baseline | 0.231 [0.199, 0.300] | 0.324 | 0.517 | 0.996 | 2,163,435 | 0.0112 | 0.231 / 0.310 | - |
| b_plus_behavioral | 0.443 [0.402, 0.505] | 0.411 | 0.664 | 0.834 | 1,684,945 | 0.0083 | 0.442 / 0.662 | False |
| c_plus_graph | 0.448 [0.412, 0.499] | 0.383 | 0.559 | 0.837 | 3,623,089 | 0.0078 | 0.448 / 0.411 | False |
| d_plus_behavioral_plus_graph | 0.430 [0.381, 0.500] | 0.397 | 0.631 | 0.842 | 1,701,445 | 0.0080 | 0.429 / 0.686 | False |

> WARNING: PR-AUC up but expected cost UP: threshold/calibration transfer problem, check before claiming lift

## paysim_with_balances (synthetic)

| variant | PR-AUC [CI] | recall@p90 | recall@1%FPR | FPR legit | cost | Brier | new/known PR-AUC | CI overlaps base |
|---|---|---|---|---|---|---|---|---|
| a_tabular_baseline | 0.999 [0.998, 1.000] | 0.999 | 0.999 | 0.000 | 20,752,984 | 0.0000 | 0.999 / 1.000 | - |
| b_plus_behavioral | 0.999 [0.998, 1.000] | 1.000 | 1.000 | 0.000 | 752,954 | 0.0000 | 0.999 / 1.000 | True |
| c_plus_graph | 0.999 [0.998, 1.000] | 1.000 | 1.000 | 0.000 | 752,954 | 0.0000 | 0.999 / 1.000 | True |
| d_plus_behavioral_plus_graph | 0.999 [0.998, 1.000] | 1.000 | 1.000 | 0.000 | 752,954 | 0.0000 | 0.999 / 1.000 | True |

> WARNING: LABEL LEAK: balance columns make PaySim trivially separable (PR-AUC ~1). Ablation uninformative.

PaySim is SYNTHETIC. with_balances is label-leaking: never read it as real-world performance.