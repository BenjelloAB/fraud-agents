"""IEEE-CIS has no customer id. `uid` is a PROXY entity: card1 + addr1 + (account-age day offset).

uid = f"{card1}_{addr1}_{floor(TransactionDT/86400 - D1)}"   (D1 = days since the card's first txn)
Missing addr1 -> -1; missing D1 -> -999999 (all such rows with the same card1/addr1 are lumped).

WARNING: tx counts / singleton flags computed here use the WHOLE dataset (look-ahead). They are
EDA diagnostics only. Any model feature derived from entity history must be computed as-of (M2).
"""
from __future__ import annotations
import numpy as np
import pandas as pd


def build_uid(df: pd.DataFrame) -> pd.Series:
    card1 = df["card1"].fillna(-1).astype("int64").astype(str)
    addr1 = df["addr1"].fillna(-1).astype("int64").astype(str)
    day0 = np.floor(df["TransactionDT"].astype("float64") / 86400.0 - df["D1"].astype("float64"))
    day0 = day0.fillna(-999999).astype("int64").astype(str)
    return (card1 + "_" + addr1 + "_" + day0).rename("entity_id")


def build_entity_map(df: pd.DataFrame) -> pd.DataFrame:
    uid = build_uid(df)
    cnt = uid.map(uid.value_counts())
    return pd.DataFrame({"TransactionID": df["TransactionID"].to_numpy(),
                         "entity_id": uid.to_numpy(),
                         "is_singleton_entity": (cnt.to_numpy() == 1)})


def entity_diagnostics(df: pd.DataFrame, entity: pd.Series) -> dict:
    """Proxy-quality diagnostics (see ADR 003)."""
    d = pd.DataFrame({"e": entity.to_numpy(), "y": df["isFraud"].to_numpy(),
                      "email": df["P_emaildomain"].to_numpy(), "dev": df["DeviceInfo"].to_numpy()})
    g = d.groupby("e", sort=False)
    size = g.size()
    multi = size[size > 1].index
    out = {
        "n_transactions": int(len(d)),
        "n_unique_uid": int(len(size)),
        "tx_per_entity": {"mean": float(size.mean()), "median": float(size.median()),
                          "p95": float(size.quantile(0.95)), "max": int(size.max())},
        "singleton_share_entities": float((size == 1).mean()),
        "singleton_share_transactions": float((size == 1).sum() / len(d)),
        "n_multi_tx_entities": int(len(multi)),
    }
    # purity: among multi-tx entities, is P_emaildomain / DeviceInfo consistent (<=1 distinct non-null)?
    nun = g[["email", "dev"]].nunique(dropna=True).loc[multi]
    out["purity"] = {
        "email_consistent": float((nun["email"] <= 1).mean()),
        "device_consistent": float((nun["dev"] <= 1).mean()),
        "both_consistent": float(((nun["email"] <= 1) & (nun["dev"] <= 1)).mean()),
        "device_nan_share": float(d["dev"].isna().mean()),
        "note": "high NaN share makes device consistency optimistic (NaNs are ignored by nunique)",
    }
    # fraud concentration: share of all fraud held by the top 1% of entities (ranked by fraud count)
    fc = g["y"].sum().sort_values(ascending=False)
    k = max(1, int(np.ceil(0.01 * len(fc))))
    tot = fc.sum()
    out["fraud_concentration"] = {
        "top1pct_entities": int(k),
        "share_of_fraud_in_top1pct_entities": float(fc.iloc[:k].sum() / tot) if tot else None,
        "share_of_txns_in_top1pct_entities": float(size.loc[fc.index[:k]].sum() / len(d)),
        "entities_with_any_fraud": int((fc > 0).sum()),
    }
    # label homogeneity: among multi-tx entities with >=1 fraud, share where *all* txns are fraud
    mean_y = g["y"].mean().loc[multi]
    has = mean_y > 0
    out["fraud_label_homogeneity"] = {
        "multi_tx_entities_with_fraud": int(has.sum()),
        "share_all_txns_fraud": float((mean_y[has] == 1.0).mean()) if has.any() else None,
    }
    return out
