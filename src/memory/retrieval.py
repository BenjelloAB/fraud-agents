"""Time-safe similar-case retrieval (M8-Part 1).

Retriever A  feature_knn          cosine on the pool-standardised behavioural+graph vector.
Retriever B  graph_neighborhood   past labelled cases sharing entity_id / counterparty_id / component_id.
hybrid       alpha*A + (1-alpha)*B  (alpha = 0.5, ASSUMPTION).
Pool = store.get_labeled_rows_as_of(dataset, as_of_time): only cases decided before and LABELLED by as_of_time.
The evaluator (`evaluate_retrieval`) reuses the same ranking code on in-memory arrays with the identical
visibility predicate (tested for equivalence with the SQL query).
"""
from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from typing import Literal, Optional

import numpy as np

from src.contracts.schemas import BehaviorEvidence, Case, GraphEvidence, SimilarCaseItem, SimilarCasesCard
from src.memory.notes_guard import compact_quote
from src.memory.schema import ALL_DIMS, time_bucket, vector_from_evidence, vector_to_array

W_ENTITY, W_CP, W_COMP = 1.0, 0.8, 0.5       # graph-match weights (ASSUMPTION)
ALPHA = 0.5
MODES = ("feature_knn", "graph_neighborhood", "hybrid")
_NO_ACTION = "CHALLENGE"                     # shown only when a stored case has no recorded action


@dataclass
class Query:
    case_id: str
    entity_id: str
    counterparty_id: Optional[str]
    component_id: Optional[str]
    vec: np.ndarray                          # float32[len(ALL_DIMS)], NaN = inactive dimension


@dataclass
class Pool:
    ids: np.ndarray
    dataset: str
    decision_time: np.ndarray
    event_time: np.ndarray
    label_time: np.ndarray
    label: np.ndarray                        # int8, -1 = unknown
    action: np.ndarray
    entity: np.ndarray
    cp: np.ndarray
    comp: np.ndarray
    X: np.ndarray                            # float32 (n, D)

    def visible(self, as_of: int, exclude: Optional[str] = None) -> np.ndarray:
        """Indices visible at as_of: SAME predicate as CaseStore.get_labeled_rows_as_of."""
        m = (self.decision_time < as_of) & (self.label_time <= as_of)
        if exclude is not None:
            m &= self.ids != exclude
        return np.flatnonzero(m)


def pool_from_rows(rows: list[dict], dataset: str) -> Pool:
    n = len(rows)
    big = np.iinfo(np.int64).max
    X = np.full((n, len(ALL_DIMS)), np.nan, np.float32)
    for i, r in enumerate(rows):
        if r["feature_vector_json"]:
            X[i] = vector_to_array(json.loads(r["feature_vector_json"]))
    obj = lambda k: np.array([r[k] for r in rows], dtype=object)
    return Pool(ids=obj("case_id"), dataset=dataset,
                decision_time=np.array([r["decision_time"] for r in rows], np.int64),
                event_time=np.array([r["event_time"] for r in rows], np.int64),
                label_time=np.array([big if r["label_time"] is None else r["label_time"] for r in rows], np.int64),
                label=np.array([-1 if r["analyst_label"] is None else r["analyst_label"] for r in rows], np.int8),
                action=obj("action"), entity=obj("entity_id"), cp=obj("counterparty_id"),
                comp=obj("component_id"), X=X)


# ------------------------------------------------------------------ scoring
def _knn_sim(pool: Pool, idx: np.ndarray, q: Query) -> np.ndarray:
    active = ~np.isnan(q.vec)
    if not active.any() or len(idx) == 0:
        return np.zeros(len(idx))
    X = pool.X[idx][:, active].astype(np.float64)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mu, sd = np.nanmean(X, axis=0), np.nanstd(X, axis=0)
    mu = np.nan_to_num(mu)
    sd = np.where(~np.isfinite(sd) | (sd < 1e-6), 1.0, sd)
    Z = np.nan_to_num((X - mu) / sd)                          # pool-NaN -> 0 (no contribution)
    qz = (q.vec[active].astype(np.float64) - mu) / sd
    denom = np.linalg.norm(Z, axis=1) * np.linalg.norm(qz)
    cos = np.divide(Z @ qz, denom, out=np.zeros(len(idx)), where=denom > 0)
    return (np.clip(cos, -1.0, 1.0) + 1.0) / 2.0              # [0,1], 0.5 = orthogonal


def _graph_sim(pool: Pool, idx: np.ndarray, q: Query):
    """Weighted share of the query's available link fields shared with each pool case."""
    n = len(idx)
    ent, cp, comp = pool.entity[idx], pool.cp[idx], pool.comp[idx]
    m_ent = (ent == q.entity_id) | (cp == q.entity_id)
    m_cp = np.zeros(n, bool)
    m_comp = np.zeros(n, bool)
    avail = W_ENTITY
    if q.counterparty_id:
        m_cp = (cp == q.counterparty_id) | (ent == q.counterparty_id)
        avail += W_CP
    if q.component_id:
        m_comp = comp == q.component_id
        avail += W_COMP
    sim = (W_ENTITY * m_ent + W_CP * m_cp + W_COMP * m_comp) / avail
    return sim, {"entity_id": m_ent, "counterparty_id": m_cp, "component_id": m_comp}


def rank(pool: Pool, idx: np.ndarray, q: Query, mode: str, k: int, alpha: float = ALPHA):
    """Top-k (pool index, score, matched_fields) among `idx`."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    if len(idx) == 0:
        return []
    knn = _knn_sim(pool, idx, q) if mode != "graph_neighborhood" else None
    gsim, gm = _graph_sim(pool, idx, q) if mode != "feature_knn" else (None, None)
    if mode == "feature_knn":
        score, cand = knn, np.arange(len(idx))
    elif mode == "graph_neighborhood":
        cand = np.flatnonzero(gsim > 0)
        score = gsim
    else:
        score, cand = alpha * knn + (1 - alpha) * gsim, np.arange(len(idx))
    if len(cand) == 0:
        return []
    ev = pool.event_time[idx][cand]
    cid = pool.ids[idx][cand].astype(str)
    order = np.lexsort((cid, -ev, -score[cand]))[:k]          # score desc, recency desc, id asc (deterministic)
    out = []
    for o in order:
        j = cand[o]
        fields = [f for f in ("entity_id", "counterparty_id", "component_id") if gm and gm[f][j]]
        out.append((int(idx[j]), float(np.clip(score[j], 0.0, 1.0)), fields))
    return out


def query_from_case(case: Case, behavior: Optional[BehaviorEvidence], graph: Optional[GraphEvidence]) -> Query:
    return Query(case.case_id, case.entity_id, case.counterparty_id,
                 graph.component_id if graph else None,
                 vector_to_array(vector_from_evidence(behavior, graph, case.amount)))


# ------------------------------------------------------------------ public tool
def retrieve_similar_cases(case: Case, as_of_time: int, store, behavior: Optional[BehaviorEvidence] = None,
                           graph: Optional[GraphEvidence] = None, k: int = 3,
                           mode: Literal["feature_knn", "graph_neighborhood", "hybrid"] = "hybrid") -> SimilarCasesCard:
    """Time-safe: only cases decided before, and labelled by, `as_of_time` can appear."""
    if not isinstance(k, int) or isinstance(k, bool) or not (1 <= k <= 10):
        raise ValueError("k must be an int in 1..10")
    rows = store.get_labeled_rows_as_of(case.dataset, as_of_time)
    pool = pool_from_rows(rows, case.dataset)
    idx = pool.visible(as_of_time, exclude=case.case_id)
    top = rank(pool, idx, query_from_case(case, behavior, graph), mode, k)
    notes = store.get_notes_as_of([str(pool.ids[i]) for i, _, _ in top], as_of_time)
    items = []
    for i, s, fields in top:
        lab = int(pool.label[i])
        act = pool.action[i]
        items.append(SimilarCaseItem(
            case_id=str(pool.ids[i]), similarity=s, label={1: "fraud", 0: "legit"}.get(lab, "unknown"),
            action=act if act in ("APPROVE", "CHALLENGE", "HOLD", "BLOCK") else _NO_ACTION,
            time_bucket=time_bucket(as_of_time - int(pool.event_time[i]), case.dataset), matched_fields=fields,
            quoted_analyst_note=compact_quote(notes.get(str(pool.ids[i])))))
    return SimilarCasesCard(as_of_time=int(as_of_time), retriever=mode, items=items)


# ------------------------------------------------------------------ evaluation
def evaluate_retrieval(pool: Pool, queries: list[tuple[Query, int, int]], k: int = 3, alpha: float = ALPHA) -> dict:
    """queries = (Query, as_of_time, true_label). For each mode, precision@k = fraction of the k retrieved
    cases whose label equals the query's true label (missing slots count as misses), plus coverage,
    precision over non-empty results, per-class precision and the random-retrieval baseline."""
    res = {}
    for mode in MODES:
        agree, agree_ne, base, cover, p_f, p_l, per_q = [], [], [], 0, [], [], []
        for q, t, y in queries:
            idx = pool.visible(t, exclude=q.case_id)
            top = rank(pool, idx, q, mode, k, alpha)
            labs = pool.label[[i for i, _, _ in top]] if top else np.array([], np.int8)
            hits = int((labs == y).sum())
            prev = float((pool.label[idx] == 1).mean()) if len(idx) else float("nan")
            a = hits / k
            agree.append(a); base.append(prev if y == 1 else 1 - prev); per_q.append(a)
            if top:
                cover += 1
                agree_ne.append(hits / len(top))
            (p_f if y == 1 else p_l).append(a)
        n = len(queries)
        sd = float(np.std(per_q, ddof=1)) if n > 1 else 0.0
        mean = lambda x: float(np.nanmean(x)) if len(x) else None
        res[mode] = {"n_queries": n, f"precision_at_{k}": mean(agree),
                     "ci95": [mean(agree) - 1.96 * sd / max(n, 1) ** 0.5, mean(agree) + 1.96 * sd / max(n, 1) ** 0.5],
                     f"precision_at_{k}_when_nonempty": mean(agree_ne), "coverage": cover / max(n, 1),
                     f"precision_at_{k}_fraud_queries": mean(p_f), f"precision_at_{k}_legit_queries": mean(p_l),
                     "random_baseline": mean(base), "n_fraud_queries": len(p_f)}
    return res
