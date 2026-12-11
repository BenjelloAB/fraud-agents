# M1 baseline summary (TEST set)

| model | PR-AUC [95% CI] | recall@P90 | recall@1%FPR | alert rate | FPR legit | exp. cost | Brier | ROC-AUC | new-entity PR-AUC | val alerts @P90 (TP) |
|---|---|---|---|---|---|---|---|---|---|---|
| IEEE-CIS (real) | 0.4956 [0.455, 0.533] | 0.2961 | 0.4402 | 0.1838 | 0.16205 | 162967 | 0.02298 | 0.8833 | 0.5009 | 1191 (1075) |
| PaySim WITH balances (leaky) | 0.9995 [0.999, 1.000] | 0.9995 | 0.9995 | 0.0042 | 0.00000 | 752949 | 0.00000 | 0.9998 | 0.9995 | 570 (570) |
| PaySim WITHOUT balances | 0.2875 [0.250, 0.342] | 0.2289 | 0.5125 | 0.4266 | 0.42418 | 2019604 | 0.00396 | 0.9398 | 0.2868 | 119 (119) |

Thresholds (P90, FPR 1%, min-cost) and calibrators are fitted on VAL only and applied once to TEST. Cost = FN: amount + 15, FP: 5 (DRAFT assumption; replaced by configs/cost_matrix.yaml in M5). recall@P90 is only meaningful when the last column shows a large number of val alerts: precision >= 0.90 on a handful of alerts is noise. PaySim is synthetic and its balance columns leak the label: never quote PaySim numbers as real-world performance.

Trivial `isFlaggedFraud` rule on PaySim test: recall=0.0032, precision=1.0000, alert rate=0.000014.
