from __future__ import annotations
from pathlib import Path
from typing import Literal
import numpy as np, pandas as pd, yaml

_ROOT = Path(__file__).resolve().parents[2]
_y = _ROOT / "configs" / "features.yaml"
_CFG = yaml.safe_load(_y.read_text(encoding="utf-8")) if _y.exists() else {}
MIN_HIST_Z = int(_CFG.get("min_history_for_zscore", 3))
WINDOWS = {"ieee": (3600, 86400, 604800), "paysim": (1, 24, 168)}
_SPEC = {"ieee": dict(ent="entity_id", t="TransactionDT", id="TransactionID", amt="TransactionAmt"),
         "paysim": dict(ent="nameOrig", t="step", id="tx_id", amt="amount")}
BEH_IEEE = ["velocity_1h", "velocity_24h", "velocity_7d", "amount_sum_24h", "prior_count", "has_history", "amount_zscore",
            "amount_ratio_to_max", "new_device", "new_email", "new_address", "time_since_last_tx", "unusual_hour"]
BEH_PAYSIM = ["velocity_1h", "velocity_24h", "velocity_7d", "amount_sum_24h", "prior_count", "has_history", "amount_zscore",
              "amount_ratio_to_max", "time_since_last_tx", "unusual_hour", "new_counterparty",
              "dest_in_degree_so_far", "dest_distinct_senders_so_far", "dest_age_steps"]
BALANCE_FEATURES = ["orig_balance_error", "dest_balance_error", "amount_to_orig_balance_ratio"]


def zscore(a, mean, std):
    return (a - mean) / np.maximum(std, 1e-3 * np.maximum(np.abs(mean), 1.0))


def _cum_at(cs, pos, gs):
    """Somme cumulée (inclusive, par groupe) à la position pos-1 ; 0 si aucune ligne antérieure dans le groupe."""
    out = np.zeros(len(pos))
    m = pos > gs
    out[m] = cs[pos[m] - 1]
    return out


def _unsort(order, v):
    r = np.empty_like(v)
    r[order] = v
    return r


def _new_flag(e, vals, t):
    codes = pd.factorize(pd.Series(vals).astype(str))[0]
    first = pd.Series(t).groupby([e, codes]).transform("min").to_numpy()
    return first >= t   # jamais vu STRICTEMENT avant t


def compute_behavioral_features(df: pd.DataFrame, dataset: Literal["ieee", "paysim"]) -> pd.DataFrame:
    sp, (w1, w24, w7) = _SPEC[dataset], WINDOWS[dataset]
    if not df.index.is_unique:
        raise ValueError("df.index doit être unique")
    ent = pd.factorize(df[sp["ent"]])[0].astype(np.int64)
    t = df[sp["t"]].to_numpy().astype(np.int64)
    amt = df[sp["amt"]].to_numpy(dtype=float)
    order = np.lexsort((df[sp["id"]].to_numpy(), t, ent))      # tri (entité, temps, id)
    e, ts, a = ent[order], t[order], amt[order]
    tmin = int(ts.min()); OFF = w7 + 1; BIG = int(ts.max() - tmin) + 2 * w7 + 10
    tp = ts - tmin + OFF
    key = e * BIG + tp
    gs = np.searchsorted(e, e, "left")
    idx = np.searchsorted(key, key, "left")                     # lignes strictement antérieures = gs..idx-1
    pn = idx - gs
    lo1, lo24, lo7 = (np.searchsorted(key, key - w, "right") for w in (w1, w24, w7))
    sg = pd.Series(a).groupby(e)
    cs, cm = sg.cumsum().to_numpy(), sg.cummax().to_numpy()
    cs2 = pd.Series(a * a).groupby(e).cumsum().to_numpy()
    s1, s2 = _cum_at(cs, idx, gs), _cum_at(cs2, idx, gs)
    mean = s1 / np.maximum(pn, 1)
    std = np.sqrt(np.maximum((s2 - pn * mean ** 2) / np.maximum(pn - 1, 1), 0.0))
    pmax = np.where(pn > 0, cm[np.maximum(idx - 1, 0)], np.nan)
    last = np.where(pn > 0, ts[np.maximum(idx - 1, 0)], np.nan)
    hr = (ts // 3600) % 24 if dataset == "ieee" else ts % 24
    gh = e * 24 + hr; kh = gh * BIG + tp
    oh = np.argsort(kh, kind="stable"); khs, ghs = kh[oh], gh[oh]
    prior_h = np.searchsorted(khs, kh, "left") - np.searchsorted(ghs, gh, "left")
    out = {
        "velocity_1h": (idx - lo1).astype(np.int32), "velocity_24h": (idx - lo24).astype(np.int32),
        "velocity_7d": (idx - lo7).astype(np.int32),
        "amount_sum_24h": _cum_at(cs, idx, gs) - _cum_at(cs, lo24, gs),
        "prior_count": pn.astype(np.int32), "has_history": pn > 0,
        "amount_zscore": np.where(pn >= MIN_HIST_Z, zscore(a, mean, std), np.nan),
        "amount_ratio_to_max": np.where((pn >= 1) & (pmax > 0), a / np.where(pmax > 0, pmax, 1.0), np.nan),
        "time_since_last_tx": ts - last,
        "unusual_hour": (pn >= 5) & (prior_h / np.maximum(pn, 1) < 0.05),
    }
    if dataset == "ieee":
        for name, col in (("new_device", "DeviceInfo"), ("new_email", "P_emaildomain"), ("new_address", "addr1")):
            out[name] = _new_flag(e, df[col].to_numpy()[order], ts)
    else:
        out["new_counterparty"] = _new_flag(e, df["nameDest"].to_numpy()[order], ts)
    res = pd.DataFrame({k: _unsort(order, np.asarray(v)) for k, v in out.items()}, index=df.index)
    if dataset == "paysim":                                      # features côté destinataire (strict < t)
        dst = pd.factorize(df["nameDest"])[0].astype(np.int64)
        od = np.lexsort((t, dst)); d_o, t_o = dst[od], t[od]
        tpo = t_o - tmin + OFF; kd = d_o * BIG + tpo
        gsd = np.searchsorted(d_o, d_o, "left")
        indeg = np.searchsorted(kd, kd, "left") - gsd
        pf = pd.DataFrame({"d": d_o, "o": ent[od], "t": tpo}).groupby(["d", "o"], as_index=False)["t"].min()
        pk = np.sort(pf["d"].to_numpy() * BIG + pf["t"].to_numpy())
        dist = np.searchsorted(pk, kd, "left") - np.searchsorted(pk, d_o * BIG, "left")
        res["dest_in_degree_so_far"] = _unsort(od, indeg.astype(np.int32))
        res["dest_distinct_senders_so_far"] = _unsort(od, dist.astype(np.int32))
        res["dest_age_steps"] = _unsort(od, (t_o - t_o[gsd]).astype(np.int32))
        if {"oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest"} <= set(df.columns):
            res["orig_balance_error"] = df["oldbalanceOrg"] - df["amount"] - df["newbalanceOrig"]
            res["dest_balance_error"] = df["oldbalanceDest"] + df["amount"] - df["newbalanceDest"]
            ob = df["oldbalanceOrg"].where(df["oldbalanceOrg"] > 0)
            res["amount_to_orig_balance_ratio"] = df["amount"] / ob
    return res