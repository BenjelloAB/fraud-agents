"""SQLite DDL, feature-vector definition and the selective-label helper for the case store."""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

LABEL_SOURCES = ("analyst_review", "chargeback_delayed", "random_audit")
UNIT_SECONDS = {"ieee": 1, "paysim": 3600}           # IEEE time = seconds, PaySim time = hours (steps)
# ASSUMPTIONS (to sensitivity-test in M10; move to a config when one is owned by this module)
DEFAULT_REVIEW_LATENCY = {"ieee": 4 * 3600, "paysim": 4}       # analyst/step-up resolves in ~4 h
DEFAULT_AUDIT_RATE = 0.01

DDL = [
    """CREATE TABLE IF NOT EXISTS cases (
        case_id TEXT PRIMARY KEY, dataset TEXT NOT NULL, transaction_id TEXT NOT NULL,
        entity_id TEXT NOT NULL, counterparty_id TEXT, component_id TEXT,
        event_time INTEGER NOT NULL, decision_time INTEGER NOT NULL,
        label_time INTEGER, analyst_label INTEGER, human_outcome TEXT, action TEXT,
        model_version TEXT, prompt_version TEXT, feature_vector_json TEXT, record_json TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS label_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL, recorded_at_time INTEGER NOT NULL,
        source TEXT NOT NULL CHECK (source IN ('analyst_review','chargeback_delayed','random_audit')),
        label INTEGER NOT NULL CHECK (label IN (0,1)), analyst_id TEXT NOT NULL, sanitized_note TEXT,
        FOREIGN KEY (case_id) REFERENCES cases(case_id))""",
    "CREATE INDEX IF NOT EXISTS idx_cases_asof ON cases(dataset, decision_time, label_time)",
    "CREATE INDEX IF NOT EXISTS idx_cases_entity ON cases(dataset, entity_id)",
    "CREATE INDEX IF NOT EXISTS idx_hist_case ON label_history(case_id, recorded_at_time)",
    # label_history is an append-only audit log: forbid UPDATE/DELETE at the database level
    """CREATE TRIGGER IF NOT EXISTS hist_no_update BEFORE UPDATE ON label_history
       BEGIN SELECT RAISE(ABORT, 'label_history is append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS hist_no_delete BEFORE DELETE ON label_history
       BEGIN SELECT RAISE(ABORT, 'label_history is append-only'); END""",
]

# ----------------------------------------------------------------- feature vector (retriever A)
BASE_DIMS = ["log_amount"]
BEHAVIOR_DIMS = ["has_history", "log_velocity_1h", "log_velocity_24h", "log_velocity_7d", "amount_zscore",
                 "amount_ratio_to_max", "new_device", "new_email", "new_address", "log_time_since_last_tx",
                 "unusual_hour", "anomaly_score", "behavior_prob"]
GRAPH_DIMS = ["entity_is_new", "log_component_size", "component_fraud_ratio", "community_fraud_rate",
              "hop_proximity", "log_known_fraud_neighbors_1hop", "log_known_fraud_neighbors_2hop",
              "log_pagerank", "log_in_degree", "embedding_similarity_to_fraud",
              "pattern_ring", "pattern_chain", "pattern_hub"]
ALL_DIMS = BASE_DIMS + BEHAVIOR_DIMS + GRAPH_DIMS
_l = lambda x: math.log1p(max(float(x), 0.0))


def vector_from_evidence(behavior, graph, amount: Optional[float] = None) -> dict[str, Optional[float]]:
    """Numeric vector over ALL_DIMS. A group whose evidence is absent is None (NaN): the retriever
    then ignores those dimensions (this is how behavior_only / no-graph queries stay comparable)."""
    v: dict[str, Optional[float]] = {d: None for d in ALL_DIMS}
    if amount is not None:
        v["log_amount"] = _l(amount)
    if behavior is not None:
        v.update(has_history=float(behavior.has_history), log_velocity_1h=_l(behavior.velocity_1h),
                 log_velocity_24h=_l(behavior.velocity_24h), log_velocity_7d=_l(behavior.velocity_7d),
                 amount_zscore=behavior.amount_zscore if behavior.amount_zscore is not None else 0.0,
                 amount_ratio_to_max=behavior.amount_ratio_to_max or 0.0,
                 new_device=float(behavior.new_device), new_email=float(behavior.new_email),
                 new_address=float(behavior.new_address),
                 log_time_since_last_tx=_l(behavior.time_since_last_tx or 0.0),
                 unusual_hour=float(behavior.unusual_hour), anomaly_score=behavior.anomaly_score,
                 behavior_prob=behavior.behavior_prob)
    if graph is not None:
        h = graph.hops_to_known_fraud
        v.update(entity_is_new=float(graph.entity_is_new), log_component_size=_l(graph.component_size),
                 component_fraud_ratio=graph.component_fraud_ratio,
                 community_fraud_rate=graph.community_fraud_rate, hop_proximity=(1.0 / h) if h else 0.0,
                 log_known_fraud_neighbors_1hop=_l(graph.known_fraud_neighbors_1hop),
                 log_known_fraud_neighbors_2hop=_l(graph.known_fraud_neighbors_2hop),
                 log_pagerank=_l(graph.pagerank), log_in_degree=_l(graph.in_degree),
                 embedding_similarity_to_fraud=graph.embedding_similarity_to_fraud or 0.0,
                 pattern_ring=float(graph.suspicious_pattern == "shared_device_ring"),
                 pattern_chain=float(graph.suspicious_pattern == "mule_chain"),
                 pattern_hub=float(graph.suspicious_pattern == "hub"))
    return v


def vector_to_array(v: dict) -> np.ndarray:
    return np.array([np.nan if v.get(d) is None else float(v[d]) for d in ALL_DIMS], dtype=np.float32)


def time_bucket(age: int, dataset: str) -> str:
    """'2d_ago' / '5h_ago' from an age in dataset time units (never a calendar date)."""
    secs = max(int(age), 0) * UNIT_SECONDS[dataset]
    d, h = secs // 86400, secs // 3600
    return f"{d}d_ago" if d >= 1 else f"{h}h_ago"


def label_policy(action: str, decision_time: int, dataset: str, label_delay: int, rng: np.random.Generator,
                 audit_rate: float = DEFAULT_AUDIT_RATE, review_latency: Optional[int] = None):
    """Selective labels (course S1-2): returns (label_time, source).
    APPROVE -> label only after label_delay (chargeback), except a random audit sample (default 1%)
    that an analyst reviews quickly; CHALLENGE/HOLD/BLOCK -> fast analyst outcome."""
    lat = DEFAULT_REVIEW_LATENCY[dataset] if review_latency is None else review_latency
    if action == "APPROVE":
        if rng.random() < audit_rate:
            return decision_time + lat, "random_audit"
        return decision_time + label_delay, "chargeback_delayed"
    return decision_time + lat, "analyst_review"
