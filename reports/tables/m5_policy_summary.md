# M5 policy + fusion summary (TEST)

Cost matrix: `configs/cost_matrix.yaml` (version v1) -- every constant is a HYPOTHESIS (see sensitivity). Thresholds/calibrators fitted on val only; test scored once per mode.

## Fusion model quality

| variant | mode | pr_auc | 95% CI (block bootstrap) | recall@p90 | recall@1%FPR | brier | A1 ref delta pr_auc |
|---|---|---|---|---|---|---|---|
| IEEE-CIS | full | 0.6297 | [0.5905, 0.6665] | 0.4191 | 0.5689 | 0.01908 | -0.0076 |
| IEEE-CIS | behavior_only | 0.4988 | [0.4582, 0.5389] | 0.2682 | 0.4197 | 0.02319 | -0.0085 |
| PaySim with_balances (label-leaking) | full | 0.9995 | [0.9989, 1.0000] | 0.9995 | 0.9995 | 0.00000 | 0.0002 |
| PaySim with_balances (label-leaking) | behavior_only | 0.9995 | [0.9989, 1.0000] | 0.9995 | 0.9995 | 0.00000 | 0.0002 |
| PaySim without_balances | full | 0.4459 | [0.4065, 0.5089] | 0.4022 | 0.7913 | 0.00329 | 0.0161 |
| PaySim without_balances | behavior_only | 0.4297 | [0.3890, 0.4944] | 0.4057 | 0.7656 | 0.00347 | -0.0129 |

## Deterministic expected-cost policy (reference for Ablation A5)

| variant | mode | realized cost / txn | always-APPROVE / txn | saving vs APPROVE | oracle / txn | fraud held/blocked | legit friction | APPROVE | CHALLENGE | HOLD | BLOCK |
|---|---|---|---|---|---|---|---|---|---|---|---|
| IEEE-CIS | full | 1.3342 | 5.8235 | 0.771 | 0.0870 | 0.594 | 0.1783 | 0.7970 | 0.1378 | 0.0417 | 0.0234 |
| IEEE-CIS | behavior_only | 1.6720 | 5.8235 | 0.713 | 0.0870 | 0.470 | 0.2569 | 0.7222 | 0.2050 | 0.0533 | 0.0195 |
| PaySim with_balances (label-leaking) | full | 0.8088 | 6616.7384 | 1.000 | 0.0210 | 1.000 | 0.0000 | 0.9958 | 0.0000 | 0.0000 | 0.0042 |
| PaySim with_balances (label-leaking) | behavior_only | 0.8088 | 6616.7384 | 1.000 | 0.0210 | 1.000 | 0.0000 | 0.9958 | 0.0000 | 0.0000 | 0.0042 |
| PaySim without_balances | full | 12.8661 | 6616.7384 | 0.998 | 0.0210 | 0.963 | 0.3002 | 0.6971 | 0.0000 | 0.2753 | 0.0277 |
| PaySim without_balances | behavior_only | 12.1833 | 6616.7384 | 0.998 | 0.0210 | 0.965 | 0.3004 | 0.6968 | 0.0000 | 0.2760 | 0.0272 |

## Sensitivity (27 cells: block friction x0.5/1/2, chargeback x0.5/1/2, challenge catch 0.5/0.75/0.95)

| variant | mode | cost/txn min | median | max | beats always-APPROVE in all cells |
|---|---|---|---|---|---|
| IEEE-CIS | full | 0.9557 | 1.3342 | 1.6753 | True (27/27) |
| IEEE-CIS | behavior_only | 1.1994 | 1.6720 | 2.0985 | True (27/27) |
| PaySim with_balances (label-leaking) | full | 0.8087 | 0.8088 | 0.8089 | True (27/27) |
| PaySim with_balances (label-leaking) | behavior_only | 0.8087 | 0.8088 | 0.8089 | True (27/27) |
| PaySim without_balances | full | 9.6282 | 12.8661 | 14.4689 | True (27/27) |
| PaySim without_balances | behavior_only | 9.0726 | 12.1833 | 13.9684 | True (27/27) |

## Caveats

- PaySim is synthetic; `with_balances` leaks the label through balance identities. Never read PaySim numbers as real-world performance.
- Costs are hypothetical constants, not measured losses; realized cost uses the same matrix with the true label.
- Fusion is trained with 30% graph masking (train only). `behavior_only` is scored by masking graph columns on val/test.
- A1 deltas are reference only: A1 used `g_account_lifetime` and no masking, so it is not an exact counterpart.
- If a features table was missing at run time the per-variant JSON `notes` says so.
