"""Per-snapshot graph projections for M4 (pure pandas/scipy: runs without Docker).

A snapshot S_k has cutoff c. Everything visible in S_k obeys the Golden Anti-Leakage Rules:
  * structure : only links/edges with time (first_seen / step) <  c
  * labels    : a fraud transaction is "known" at c iff event_time < c AND label_time <= c
  * supernodes: attribute degree is computed INSIDE the snapshot (no look-ahead degree)

IEEE projection  (UNDIRECTED, bipartite): Entity -- Device | EmailDomain | Address.
PaySim projection (NATURAL/directed)    : Account -[TRANSFER|CASH_OUT]-> Account.

NOTE: the IEEE attribute keys are defined here (IEEE_ATTR_COLUMNS). 3B's loaders.py was not
visible when this was written: if it keys Device/Email/Address differently, align them here,
otherwise Neo4j-vs-NetworkX parity (m3_graph_parity) will differ.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd
import scipy.sparse as sp

INF = np.int64(2**62)
PAYSIM_TYPES = ("TRANSFER", "CASH_OUT")
# attribute type -> columns of the standardised tx table that feed it
IEEE_ATTR_COLUMNS: dict[str, tuple[str, ...]] = {
    "device": ("device",), "email": ("email_p", "email_r"), "addr": ("addr",)}
CAP_KEY = {"device": "Device", "email": "EmailDomain", "addr": "Address"}  # graph.yaml names


@dataclass
class SnapshotGraph:
    dataset: str
    cutoff: int
    node_ids: np.ndarray            # entity ids first (IEEE: then attribute nodes)
    n_entity: int
    und: sp.csr_matrix              # symmetric 0/1 pattern over ALL nodes (WCC/Louvain/FastRP)
    directed: Optional[sp.csr_matrix]  # PaySim natural orientation (counts); None for IEEE
    entity_adj: sp.csr_matrix       # n_entity x n_entity 0/1, zero diagonal (guilt-by-association)
    known_fraud: np.ndarray         # bool[n_entity]
    first_seen: np.ndarray          # int64[n_entity]
    in_degree: np.ndarray           # int64[n_entity]
    chain_flag: np.ndarray          # bool[n_entity] (PaySim mule chain completed before cutoff)
    meta: dict = field(default_factory=dict)


def _pattern(m: sp.spmatrix) -> sp.csr_matrix:
    m = sp.csr_matrix(m)
    m.sum_duplicates()
    m.eliminate_zeros()
    m.data = np.ones_like(m.data, dtype=np.float32)
    return m


def _known_time(is_fraud, event_time, label_time):
    """Time from which a transaction's fraud label is usable: label_time AND after the event."""
    return np.where(np.asarray(is_fraud) == 1,
                    np.maximum(np.asarray(label_time), np.asarray(event_time) + 1), INF).astype(np.int64)


# ============================================================ IEEE
def prepare_ieee_tx(merged: pd.DataFrame, entity_map: pd.DataFrame, label_delay: int) -> pd.DataFrame:
    """Standardised IEEE table: tx_id, entity_id, event_time, label_time, is_fraud, amount,
    device, email_p, email_r, addr."""
    need = ["TransactionID", "TransactionDT", "isFraud", "TransactionAmt", "DeviceInfo",
            "P_emaildomain", "R_emaildomain", "addr1", "addr2"]
    m = merged[need].merge(entity_map[["TransactionID", "entity_id"]], on="TransactionID",
                           how="left", validate="one_to_one")
    if m["entity_id"].isna().any():
        raise ValueError("entity_map does not cover every TransactionID")
    a1, a2 = m["addr1"], m["addr2"]
    addr = a1.fillna(-1).astype(int).astype(str) + "_" + a2.fillna(-1).astype(int).astype(str)
    addr = addr.where(a1.notna())
    ev = m["TransactionDT"].astype("int64")
    return pd.DataFrame({
        "tx_id": m["TransactionID"].to_numpy(), "entity_id": m["entity_id"].astype(str).to_numpy(),
        "event_time": ev.to_numpy(), "label_time": (ev + int(label_delay)).to_numpy(),
        "is_fraud": m["isFraud"].astype("int8").to_numpy(), "amount": m["TransactionAmt"].to_numpy(),
        "device": m["DeviceInfo"].to_numpy(), "email_p": m["P_emaildomain"].to_numpy(),
        "email_r": m["R_emaildomain"].to_numpy(), "addr": addr.to_numpy()})


class IeeeProjector:
    def __init__(self, tx: pd.DataFrame, caps: dict[str, int]):
        """caps: {"device": 100, "email": 500, "addr": 200} (max distinct entities per attribute)."""
        self.caps = caps
        ev = tx["event_time"].to_numpy()
        ent = tx["entity_id"]
        first = pd.Series(ev, index=ent.to_numpy()).groupby(level=0).min().sort_values(kind="stable")
        self.ent_first_sorted = first
        kt = pd.Series(_known_time(tx["is_fraud"], ev, tx["label_time"]), index=ent.to_numpy())
        self.ent_known_time = kt.groupby(level=0).min()
        parts = []
        for atype, cols in IEEE_ATTR_COLUMNS.items():
            for c in cols:
                s = tx.loc[tx[c].notna(), ["entity_id", c, "event_time"]]
                if len(s):
                    parts.append(pd.DataFrame({"entity_id": s["entity_id"].to_numpy(),
                                               "attr": atype + ":" + s[c].astype(str).to_numpy(),
                                               "attr_type": atype, "first_seen": s["event_time"].to_numpy()}))
        if parts:
            links = pd.concat(parts, ignore_index=True)
            links = links.groupby(["entity_id", "attr", "attr_type"], as_index=False)["first_seen"].min()
        else:
            links = pd.DataFrame({"entity_id": [], "attr": [], "attr_type": [], "first_seen": []})
        self.links = links.sort_values("first_seen", kind="stable").reset_index(drop=True)

    def snapshot(self, cutoff: int) -> SnapshotGraph:
        fs = self.ent_first_sorted
        n_e = int(np.searchsorted(fs.to_numpy(), cutoff, side="left"))   # first_seen < cutoff
        ents = fs.index[:n_e].to_numpy()
        ent_idx = pd.Index(ents)
        n_l = int(np.searchsorted(self.links["first_seen"].to_numpy(), cutoff, side="left"))
        lk = self.links.iloc[:n_l]
        if len(lk):                                   # snapshot-local supernode filter
            deg = lk.groupby("attr")["entity_id"].nunique()
            cap = lk["attr_type"].map(self.caps).to_numpy()
            ok = (deg.reindex(lk["attr"]).to_numpy() <= cap)
            lk = lk[ok]
        attrs = pd.Index(lk["attr"].unique()) if len(lk) else pd.Index([])
        n_a = len(attrs)
        ei = ent_idx.get_indexer(lk["entity_id"]) if len(lk) else np.array([], int)
        ai = attrs.get_indexer(lk["attr"]) if len(lk) else np.array([], int)
        N = n_e + n_a
        rows = np.r_[ei, n_e + ai]; cols = np.r_[n_e + ai, ei]
        und = _pattern(sp.coo_matrix((np.ones(len(rows), np.float32), (rows, cols)), shape=(N, N)))
        if n_a:
            B = sp.csr_matrix((np.ones(len(ei), np.float32), (ei, ai)), shape=(n_e, n_a))
            A = _pattern(B @ B.T)
            A.setdiag(0); A.eliminate_zeros()
        else:
            A = sp.csr_matrix((n_e, n_e), dtype=np.float32)
        kt = self.ent_known_time.reindex(ents).to_numpy()
        return SnapshotGraph(
            dataset="ieee", cutoff=int(cutoff), node_ids=np.r_[ents, attrs.to_numpy()].astype(object),
            n_entity=n_e, und=und, directed=None, entity_adj=A,
            known_fraud=(kt <= cutoff), first_seen=fs.to_numpy()[:n_e].astype(np.int64),
            in_degree=np.diff(A.indptr).astype(np.int64), chain_flag=np.zeros(n_e, bool),
            meta={"n_attr_nodes": int(n_a), "n_links": int(len(lk))})


# ============================================================ PaySim
def prepare_paysim_edges(df: pd.DataFrame, label_delay: int) -> pd.DataFrame:
    """TRANSFER/CASH_OUT edges: tx_id, type, src, dst, step, amount, is_fraud, label_time.
    tx_id = existing 'tx_id' column if present, else the original row index (must match M2)."""
    d = df[df["type"].isin(PAYSIM_TYPES)]
    tx_id = d["tx_id"].to_numpy() if "tx_id" in d.columns else d.index.to_numpy()
    step = d["step"].astype("int64").to_numpy()
    return pd.DataFrame({"tx_id": tx_id, "type": d["type"].astype(str).to_numpy(),
                         "src": d["nameOrig"].astype(str).to_numpy(), "dst": d["nameDest"].astype(str).to_numpy(),
                         "step": step, "amount": d["amount"].to_numpy(dtype=float),
                         "is_fraud": d["isFraud"].astype("int8").to_numpy(),
                         "label_time": step + int(label_delay)})


def mule_chain_times(type_, src_c, dst_c, step, amount, n_codes, max_delay, min_ratio) -> np.ndarray:
    """chain_time[acc] = earliest CASH_OUT step completing (src)-TRANSFER->(acc)-CASH_OUT->(dst) with
    t.step <= c.step, c.step - t.step <= max_delay, c.amount >= min_ratio * t.amount."""
    out = np.full(n_codes, INF, dtype=np.int64)
    tm, cm = (type_ == "TRANSFER"), (type_ == "CASH_OUT")
    t = pd.DataFrame({"acc": dst_c[tm], "ts": step[tm], "ta": amount[tm]})
    c = pd.DataFrame({"acc": src_c[cm], "cs": step[cm], "ca": amount[cm]})
    if len(t) and len(c):
        j = t.merge(c, on="acc")
        j = j[(j.cs >= j.ts) & (j.cs - j.ts <= max_delay) & (j.ca >= min_ratio * j.ta)]
        if len(j):
            g = j.groupby("acc")["cs"].min()
            out[g.index.to_numpy()] = g.to_numpy()
    return out


class PaySimProjector:
    def __init__(self, edges: pd.DataFrame, max_delay: int = 24, min_ratio: float = 0.70):
        e = edges.sort_values(["step", "tx_id"], kind="stable").reset_index(drop=True)
        codes, uniques = pd.factorize(np.concatenate([e["src"].to_numpy(), e["dst"].to_numpy()]))
        n = len(e)
        self.src_c, self.dst_c = codes[:n].astype(np.int64), codes[n:].astype(np.int64)
        self.uniques = np.asarray(uniques, dtype=object)
        self.step = e["step"].to_numpy(np.int64)
        K = len(self.uniques)
        self.first_seen = np.full(K, INF, np.int64)
        np.minimum.at(self.first_seen, self.src_c, self.step)
        np.minimum.at(self.first_seen, self.dst_c, self.step)
        kt = _known_time(e["is_fraud"], self.step, e["label_time"])
        self.known_time = np.full(K, INF, np.int64)
        np.minimum.at(self.known_time, self.src_c, kt)
        np.minimum.at(self.known_time, self.dst_c, kt)
        self.chain_time = mule_chain_times(e["type"].to_numpy(), self.src_c, self.dst_c, self.step,
                                           e["amount"].to_numpy(float), K, max_delay, min_ratio)
        self.n_edges = n

    def snapshot(self, cutoff: int) -> SnapshotGraph:
        m = int(np.searchsorted(self.step, cutoff, side="left"))          # step < cutoff
        s, d = self.src_c[:m], self.dst_c[:m]
        active, inv = np.unique(np.concatenate([s, d]), return_inverse=True)
        n = len(active)
        si, di = inv[:m], inv[m:]
        D = sp.csr_matrix((np.ones(m, np.float32), (si, di)), shape=(n, n))
        D.sum_duplicates()
        und = _pattern(D + D.T)
        A = und.copy(); A.setdiag(0); A.eliminate_zeros()
        Dp = _pattern(D)
        in_deg = np.diff(Dp.T.tocsr().indptr).astype(np.int64)
        return SnapshotGraph(
            dataset="paysim", cutoff=int(cutoff), node_ids=self.uniques[active], n_entity=n, und=und,
            directed=D, entity_adj=A, known_fraud=(self.known_time[active] <= cutoff),
            first_seen=self.first_seen[active], in_degree=in_deg,
            chain_flag=(self.chain_time[active] < cutoff), meta={"n_edges": m})
