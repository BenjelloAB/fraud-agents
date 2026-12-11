# ADR 001 — Label delay (D-03)

**Status:** accepted for M1–M9; sensitivity-tested in M10. **All delay values are ASSUMPTIONS.**

## Context
A fraud label is not known when a transaction happens: it arrives after a chargeback / customer report /
investigation. Anything that learns from labels (the model's training set, graph-neighbour label features,
case-memory retrieval, calibrators, retraining) must only see labels with `label_time <= t`, where
`label_time = event_time + label_delay` (Golden Rule 3). Ignoring this makes offline numbers optimistic.

## Decision
| dataset | base delay | sensitivity (M10) | unit |
|---|---|---|---|
| IEEE-CIS | **604 800 s (7 days)** | 259 200 s (3 d), 1 209 600 s (14 d) | seconds of `TransactionDT` (relative clock) |
| PaySim | **72 steps (72 h)** | 24 steps, 168 steps | steps (1 step = 1 hour) |

Source of truth: `configs/global.yaml -> label_delay`. Nothing else hard-codes these numbers.

## Rationale (and limits)
* Neither dataset records when a label became known, so the delay cannot be *measured*; it is a modelling
  assumption. Real chargeback windows are typically weeks to months, so 7 d is on the optimistic side.
  IEEE-CIS spans only ~182 days, so a much longer delay would starve training; 14 d in the sensitivity
  grid probes the pessimistic direction.
* PaySim is synthetic with 1-hour steps over ~30 days; 72 h is a proportionate scale-down.
* Conclusions that flip between 3 d and 14 d are reported as delay-sensitive (M10), not as headline results.

## What M1 does with it
M1 uses plain chronological 70/15/15 splits (no purge). The split JSONs record
`train_rows_label_unknown_at_val_start`: train rows whose label would *not yet* be known when the val
window opens. These rows are kept in M1 (as the spec requires) but are the leak surface that M2+ label-derived
features and M8 retraining must respect; revisit purging them if that count is material.

## Split boundaries and exposure (filled by `scripts/run_m1.py`)
<!-- M1:AUTOGEN:START -->
| dataset | val_start | test_start | rows (train/val/test) | fraud (train/val/test) | train rows whose label is not yet known at val_start |
|---|---|---|---|---|---|
| ieee_cis | 10438003 | 13151880 | {'train': 413378, 'val': 88581, 'test': 88581} | {'train': 14538, 'val': 3042, 'test': 3083} | 21662 |
| paysim | 323 | 378 | {'train': 4433703, 'val': 973173, 'test': 955744} | {'train': 3633, 'val': 570, 'test': 4010} | 1150142 |
<!-- M1:AUTOGEN:END -->
