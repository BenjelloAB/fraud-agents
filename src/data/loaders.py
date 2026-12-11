"""Dataset loaders for M1. Reads data/interim/* (written by M0), never data/raw."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from src.config import ROOT, GlobalCfg, load_global

PAYSIM_BALANCE_COLS = ["oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest"]


def _dir(cfg: GlobalCfg, key: str) -> Path:
    return ROOT / cfg.paths[key]


def load_ieee_interim(cfg: GlobalCfg | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    cfg = cfg or load_global()
    d = _dir(cfg, "interim") / "ieee_cis"
    return pd.read_parquet(d / "train_transaction.parquet"), pd.read_parquet(d / "train_identity.parquet")


def merge_ieee(txn: pd.DataFrame, ident: pd.DataFrame) -> pd.DataFrame:
    """Left join identity onto transactions; adds boolean `has_identity`."""
    if ident["TransactionID"].duplicated().any():
        raise ValueError("duplicate TransactionID in identity table")
    n = len(txn)
    merged = txn.merge(ident, on="TransactionID", how="left", validate="one_to_one")
    if len(merged) != n:
        raise ValueError("left join changed row count")
    merged["has_identity"] = merged["TransactionID"].isin(ident["TransactionID"]).to_numpy()
    return merged


def build_ieee_merged(cfg: GlobalCfg | None = None, write: bool = True) -> pd.DataFrame:
    cfg = cfg or load_global()
    txn, ident = load_ieee_interim(cfg)
    merged = merge_ieee(txn, ident)
    if write:
        out = _dir(cfg, "interim") / "ieee_cis_merged.parquet"
        out.parent.mkdir(parents=True, exist_ok=True)
        merged.to_parquet(out, index=False)
    return merged


def load_ieee_merged(cfg: GlobalCfg | None = None) -> pd.DataFrame:
    cfg = cfg or load_global()
    return pd.read_parquet(_dir(cfg, "interim") / "ieee_cis_merged.parquet")


def load_paysim(cfg: GlobalCfg | None = None) -> pd.DataFrame:
    cfg = cfg or load_global()
    df = pd.read_parquet(_dir(cfg, "interim") / "paysim" / "paysim.parquet")
    df["is_merchant_dest"] = df["nameDest"].astype(str).str.startswith("M").to_numpy()
    return df


def paysim_checks(df: pd.DataFrame) -> dict:
    """Fraud only in TRANSFER/CASH_OUT (raises otherwise) + merchant flag stats."""
    fraud_types = sorted(df.loc[df["isFraud"] == 1, "type"].astype(str).unique().tolist())
    if not set(fraud_types) <= {"TRANSFER", "CASH_OUT"}:
        raise ValueError(f"PaySim fraud found outside TRANSFER/CASH_OUT: {fraud_types}")
    merch = df["is_merchant_dest"]
    return {"fraud_types": fraud_types,
            "merchant_dest_share": float(merch.mean()),
            "fraud_in_merchant_dest": int(df.loc[merch, "isFraud"].sum()),
            "rows_by_type": df["type"].astype(str).value_counts().to_dict()}


def paysim_balance_errors(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Accounting identities that hold for legit txns: orig delta and dest delta (signed)."""
    err_orig = df["oldbalanceOrg"] - df["amount"] - df["newbalanceOrig"]
    err_dest = df["oldbalanceDest"] + df["amount"] - df["newbalanceDest"]
    return err_orig, err_dest


def paysim_balance_leakage(df: pd.DataFrame) -> dict:
    """Standalone PR-AUC of each balance-error as a one-feature classifier (direction-free: the
    better of +|err| and -|err|). Descriptive EDA on the full data; nothing is fitted here."""
    y = df["isFraud"].to_numpy()
    eo, ed = paysim_balance_errors(df)
    out = {"prevalence": float(y.mean())}
    for name, e in (("err_orig", eo), ("err_dest", ed)):
        s = e.abs().to_numpy()
        out[name] = {"pr_auc_abs": float(average_precision_score(y, s)),
                     "pr_auc_neg_abs": float(average_precision_score(y, -s)),
                     "pr_auc_best_direction": float(max(average_precision_score(y, s),
                                                        average_precision_score(y, -s)))}
    return out
