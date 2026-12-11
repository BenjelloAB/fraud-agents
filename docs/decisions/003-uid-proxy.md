# ADR 003 — IEEE-CIS entity proxy `uid` (D-04)

**Status:** accepted as a *proxy*, quality quantified below. Owner: M1.

## Context
IEEE-CIS has no customer identifier, but M2 (behavioural features) and M3/M4 (graph) need an entity.

## Decision
```
uid = f"{card1}_{addr1}_{floor(TransactionDT/86400 - D1)}"     # card1/addr1 missing -> -1, D1 missing -> -999999
```
`D1` is "days since the card's first transaction"; subtracting it from the current day index recovers a
(noisy) card-creation day, so one physical account tends to keep one `uid` over time. Implemented in
`src/data/uid.py`. Output: `data/processed/ieee_cis/entity_map.parquet`
(`TransactionID, entity_id, is_singleton_entity`).

## Known limitations
* It is a proxy: collisions (different people sharing card1/addr1/offset) and splits (one person, drifting
  offset) both occur. Never describe `uid` as "customer".
* Rows with missing `D1` all fall in the `-999999` bucket per (card1, addr1) and are lumped together.
* `is_singleton_entity` and entity transaction counts use the **whole dataset (look-ahead)**. They are EDA
  diagnostics. They must not be model features; M2 recomputes anything entity-historical strictly as-of
  (`< t`).
* Entity purity uses `P_emaildomain` / `DeviceInfo`; `DeviceInfo` is mostly NaN so device consistency
  flatters the proxy.
* The `new_entities_only` evaluation slice is defined by `uid` never appearing in train; its size depends on
  this proxy.

## Measured diagnostics (filled by `scripts/run_m1.py`)
<!-- M1:AUTOGEN:START -->
```json
{
  "n_transactions": 590540,
  "n_unique_uid": 217850,
  "tx_per_entity": {
    "mean": 2.7107642873536837,
    "median": 1.0,
    "p95": 9.0,
    "max": 1414
  },
  "singleton_share_entities": 0.5748083543722745,
  "singleton_share_transactions": 0.21204660141565346,
  "n_multi_tx_entities": 92628,
  "purity": {
    "email_consistent": 0.7144060111413395,
    "device_consistent": 0.9090663730189575,
    "both_consistent": 0.6922528824977329,
    "device_nan_share": 0.7990551021099332,
    "note": "high NaN share makes device consistency optimistic (NaNs are ignored by nunique)"
  },
  "fraud_concentration": {
    "top1pct_entities": 2179,
    "share_of_fraud_in_top1pct_entities": 0.6451628514736486,
    "share_of_txns_in_top1pct_entities": 0.039379212246418535,
    "entities_with_any_fraud": 8116
  },
  "fraud_label_homogeneity": {
    "multi_tx_entities_with_fraud": 5102,
    "share_all_txns_fraud": 0.39004312034496275
  }
}
```
<!-- M1:AUTOGEN:END -->

## Re-open criteria
If the singleton share is very high, or purity is low, M2/M4 should treat entity features as weak and report
the `new_entities_only` slice prominently.
