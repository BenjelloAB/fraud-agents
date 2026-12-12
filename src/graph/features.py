"""Train/serve join for graph features (M4). ONE code path (`_lookup_frame`) serves both the
offline parquet build (`batch_graph_features`) and the online tool (`lookup_entity_graph_features`).

Snapshot rule (src.graph.snapshots): a case at event_time t uses snapshot S_k with
cutoff_k <= t < cutoff_k + cadence, i.e. a graph built ONLY from data before cutoff_k, with labels
usable only if label_time <= cutoff_k. Entities not in S_k get neutral new-entity defaults.
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from src.graph.snapshots import get_snapshot_for_time

GRAPH_FEATURE_COLS = [
    "g_entity_is_new", "g_component_size", "g_component_fraud_ratio", "g_community_fraud_rate",
    "g_known_fraud_neighbors_1hop", "g_known_fraud_neighbors_2hop", "g_hops_to_known_fraud",
    "g_pagerank", "g_in_degree", "g_account_lifetime", "g_embedding_similarity_to_fraud",
    "g_suspicious_pattern"]                      # model inputs (suspicious_pattern: categorical)
GRAPH_ID_COLS = ["g_component_id", "g_community_id"]   # identifiers: NOT model inputs
PATTERN_RANK = {"none": 0, "hub": 1, "shared_device_ring": 2, "mule_chain": 2}
DATASET_DIR = {"ieee": "ieee_cis", "paysim": "paysim"}
_NUM0 = ["component_fraud_ratio", "community_fraud_rate", "pagerank", "account_lifetime",
         "embedding_similarity_to_fraud"]
_INT0 = ["in_degree", "known_fraud_neighbors_1hop", "known_fraud_neighbors_2hop"]


class SnapshotTableStore(Mapping):
    """Lazy {snapshot_id: DataFrame(index=entity_id)}; in-memory `preload` wins over parquet files
    in `<root>/data/processed/<ieee_cis|paysim>/graph_snapshots/`."""

    def __init__(self, dataset: str, root: Optional[Path] = None, preload: Optional[dict] = None, cache: int = 3):
        if root is None:
            from src.config import ROOT
            root = ROOT
        self.dir = Path(root) / "data" / "processed" / DATASET_DIR[dataset] / "graph_snapshots"
        self.mem = dict(preload or {})
        self._cache: dict[str, pd.DataFrame] = {}
        self._max = cache

    def __getitem__(self, sid: str) -> pd.DataFrame:
        if sid in self.mem:
            return self.mem[sid]
        if sid in self._cache:
            return self._cache[sid]
        p = self.dir / f"{sid}.parquet"
        if not p.exists():
            raise KeyError(sid)
        t = pd.read_parquet(p)
        if len(self._cache) >= self._max:
            self._cache.pop(next(iter(self._cache)))
        self._cache[sid] = t
        return t

    def _ids(self):
        disk = {p.stem for p in self.dir.glob("*.parquet")} if self.dir.exists() else set()
        return sorted(disk | set(self.mem))

    def __iter__(self):
        return iter(self._ids())

    def __len__(self):
        return len(self._ids())


def snapshot_index(registry: dict, dataset: str, times) -> np.ndarray:
    """Vectorised twin of get_snapshot_for_time (same arithmetic); raises if any time precedes start."""
    r = registry[dataset]
    t = np.asarray(times, dtype=np.int64)
    if (t < r["start"]).any():
        raise ValueError("event_time before first snapshot")
    return np.minimum((t - r["start"]) // r["cadence"], len(r["snapshots"]) - 1)


def _lookup_frame(table: Optional[pd.DataFrame], ids) -> pd.DataFrame:
    """Rows of `table` for `ids` + entity_is_new; absent entities get neutral defaults."""
    ids = pd.Series(list(ids), dtype=object)
    if table is None or len(table) == 0:
        sub = pd.DataFrame(index=range(len(ids)))
        present = np.zeros(len(ids), bool)
    else:
        sub = table.reindex(ids.to_numpy())
        present = sub["component_size"].notna().to_numpy()
        sub = sub.reset_index(drop=True)
    out = pd.DataFrame(index=range(len(ids)))
    nan = pd.Series(np.nan, index=out.index)
    out["entity_is_new"] = ~present
    out["component_id"] = sub["component_id"] if "component_id" in sub else None
    out["community_id"] = sub["community_id"] if "community_id" in sub else None
    out["component_size"] = pd.to_numeric(sub.get("component_size", nan), errors="coerce").fillna(1).astype(np.int64)
    for c in _NUM0:
        out[c] = pd.to_numeric(sub.get(c, nan), errors="coerce").fillna(0.0).astype(float)
    for c in _INT0:
        out[c] = pd.to_numeric(sub.get(c, nan), errors="coerce").fillna(0).astype(np.int64)
    out["hops_to_known_fraud"] = pd.to_numeric(sub.get("hops_to_known_fraud", nan), errors="coerce").astype(float)
    pat = sub["suspicious_pattern"] if "suspicious_pattern" in sub else pd.Series("none", index=out.index)
    out["suspicious_pattern"] = pat.where(present, "none").fillna("none").astype(object)
    for c in ("component_id", "community_id"):
        out[c] = pd.Series(np.where(present, out[c].to_numpy(dtype=object), None), index=out.index, dtype=object)
    return out


def _merge_pair(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """PaySim: conservative merge of origin (a) and counterparty (b) evidence."""
    m = a.copy()
    m["entity_is_new"] = a["entity_is_new"] & b["entity_is_new"]
    for c in ["component_size", "component_fraud_ratio", "community_fraud_rate", "pagerank", "in_degree",
              "account_lifetime", "embedding_similarity_to_fraud", "known_fraud_neighbors_1hop",
              "known_fraud_neighbors_2hop"]:
        m[c] = np.maximum(a[c], b[c])
    m["hops_to_known_fraud"] = np.fmin(a["hops_to_known_fraud"], b["hops_to_known_fraud"])
    use_b = a["entity_is_new"] & ~b["entity_is_new"]
    for c in ("component_id", "community_id"):
        m[c] = pd.Series(np.where(use_b, b[c].to_numpy(dtype=object), a[c].to_numpy(dtype=object)),
                         index=a.index, dtype=object)
    ra, rb = a["suspicious_pattern"].map(PATTERN_RANK), b["suspicious_pattern"].map(PATTERN_RANK)
    m["suspicious_pattern"] = a["suspicious_pattern"].where(ra >= rb, b["suspicious_pattern"])
    return m


def lookup_entity_graph_features(dataset: str, entity_id: str, event_time: int, registry: dict,
                                 snapshot_tables, counterparty_id: Optional[str] = None) -> dict:
    """Single train/serve join. Returns GraphEvidence-named fields (+ snapshot_id, cutoff_time)."""
    snap = get_snapshot_for_time(dataset, int(event_time), registry)
    try:
        table = snapshot_tables[snap["snapshot_id"]]
    except KeyError:
        table = None
    fr = _lookup_frame(table, [entity_id])
    if dataset == "paysim" and counterparty_id:
        fr = _merge_pair(fr, _lookup_frame(table, [counterparty_id]))
    row = fr.iloc[0].to_dict()
    h = row["hops_to_known_fraud"]
    row["hops_to_known_fraud"] = None if pd.isna(h) else int(h)
    row["entity_is_new"] = bool(row["entity_is_new"])
    row["snapshot_id"], row["cutoff_time"] = snap["snapshot_id"], int(snap["cutoff_time"])
    return row


def batch_graph_features(dataset: str, df: pd.DataFrame, registry: dict, snapshot_tables,
                         entity_col: str = "entity_id", cp_col: Optional[str] = None,
                         time_col: str = "event_time") -> pd.DataFrame:
    """Vectorised version of lookup_entity_graph_features (identical row logic)."""
    k = snapshot_index(registry, dataset, df[time_col].to_numpy())
    snaps = registry[dataset]["snapshots"]
    parts = []
    for kk in np.unique(k):
        pos = np.flatnonzero(k == kk)
        sid = snaps[kk]["snapshot_id"]
        try:
            table = snapshot_tables[sid]
        except KeyError:
            table = None
        fr = _lookup_frame(table, df[entity_col].to_numpy()[pos])
        if dataset == "paysim" and cp_col:
            fr = _merge_pair(fr, _lookup_frame(table, df[cp_col].to_numpy()[pos]))
        fr.index = pos
        fr["snapshot_id"] = sid
        parts.append(fr)
    out = pd.concat(parts).sort_index()
    out.index = df.index
    out = out.rename(columns={c: f"g_{c}" for c in out.columns if c != "snapshot_id"})
    out["g_entity_is_new"] = out["g_entity_is_new"].astype(np.int8)
    return out[["snapshot_id", *GRAPH_FEATURE_COLS, *GRAPH_ID_COLS]]
