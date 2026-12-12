"""Anti-leakage tests for M4 graph features (synthetic graphs, no data/Docker needed)."""
import numpy as np
import pandas as pd

from src.contracts.schemas import Case
from src.graph.algorithms import M4Params, centroid_similarity, fastrp_numpy, iter_snapshot_tables
from src.graph.features import (SnapshotTableStore, batch_graph_features, lookup_entity_graph_features,
                               snapshot_index)
from src.graph.projections import IeeeProjector
from src.graph.snapshots import get_snapshot_for_time
from src.tools.graph_detector import graph_detector

P = M4Params(fastrp_dim=16)


def mk_registry(ds, cadence, n, label_delay=0):
    snaps = [{"snapshot_id": f"{ds}_S{k:03d}", "cutoff_time": k * cadence, "valid_from": k * cadence,
              "valid_to": (k + 1) * cadence} for k in range(n)]
    return {ds: {"cadence": cadence, "label_delay": label_delay, "start": 0, "t_min": 0,
                 "t_max": n * cadence, "snapshots": snaps}}


def tx_rows(rows):
    """rows: (entity, event_time, is_fraud, label_time, device)"""
    return pd.DataFrame([{"tx_id": i, "entity_id": e, "event_time": t, "label_time": lt, "is_fraud": f,
                          "amount": 10.0, "device": d, "email_p": None, "email_r": None, "addr": None}
                         for i, (e, t, f, lt, d) in enumerate(rows)])


def build(tx, registry):
    proj = IeeeProjector(tx, P.caps)
    tabs = {s["snapshot_id"]: t for s, t, _ in iter_snapshot_tables(proj, registry["ieee"], "ieee", P)}
    return SnapshotTableStore("ieee", root="/nonexistent", preload=tabs)


def case(entity, t=1000):
    return Case(case_id="c", dataset="ieee", transaction_id="t", entity_id=entity, amount=1.0, event_time=t)


def test_future_label_does_not_change_evidence_and_past_label_does():
    reg = mk_registry("ieee", 900, 3)           # t=1000 -> S001 (cutoff 900)
    assert get_snapshot_for_time("ieee", 1000, reg)["cutoff_time"] == 900
    base = [("A", 100, 0, 100, "dev1"), ("B", 200, 0, 200, "dev1")]
    ev0 = graph_detector(case("A"), registry=reg, tables=build(tx_rows(base), reg))
    # neighbour B has a fraud tx at event 800 whose label arrives at 950 (> cutoff 900): invisible
    fut = base + [("B", 800, 1, 950, "dev1")]
    ev_future = graph_detector(case("A"), registry=reg, tables=build(tx_rows(fut), reg))
    assert ev_future.model_dump() == ev0.model_dump()
    assert ev0.known_fraud_neighbors_1hop == 0 and ev0.hops_to_known_fraud is None
    # same tx but label arrives at 850 (<= cutoff): visible
    past = base + [("B", 800, 1, 850, "dev1")]
    ev_past = graph_detector(case("A"), registry=reg, tables=build(tx_rows(past), reg))
    assert ev_past.known_fraud_neighbors_1hop == 1 and ev_past.known_fraud_neighbors_2hop == 1
    assert ev_past.hops_to_known_fraud == 1 and ev_past.component_fraud_ratio == 0.5


def test_link_created_after_cutoff_is_invisible():
    reg = mk_registry("ieee", 900, 3)
    rows = [("A", 100, 0, 100, "dev1"), ("B", 200, 1, 250, "dev9"), ("B", 950, 0, 950, "dev1")]  # B-dev1 link at 950
    ev = graph_detector(case("A"), registry=reg, tables=build(tx_rows(rows), reg))
    assert ev.known_fraud_neighbors_1hop == 0 and ev.component_size == 1


def test_shared_device_ring_and_new_entity_and_supernode():
    reg = mk_registry("ieee", 900, 3)
    ring = [("R1", 100, 1, 150, "d"), ("R2", 120, 0, 120, "d"), ("R3", 140, 0, 140, "d")]
    store = build(tx_rows(ring), reg)
    ev = graph_detector(case("R2"), registry=reg, tables=store)
    assert ev.suspicious_pattern == "shared_device_ring" and ev.component_size == 3
    assert abs(ev.component_fraud_ratio - 1 / 3) < 1e-9 and ev.hops_to_known_fraud == 1
    new = graph_detector(case("NOBODY"), registry=reg, tables=store)
    assert new.entity_is_new and new.suspicious_pattern == "none" and new.component_size == 1
    assert new.known_fraud_neighbors_1hop == 0 and new.hops_to_known_fraud is None
    # supernode: 101 entities on one device (> cap 100) must not be linked together
    big = [(f"E{i}", 100 + i, int(i == 0), 100 + i, "bigdev") for i in range(101)]
    ev2 = graph_detector(case("E5"), registry=reg, tables=build(tx_rows(big), reg))
    assert ev2.component_size == 1 and ev2.known_fraud_neighbors_1hop == 0


def test_three_hop_distance():
    reg = mk_registry("ieee", 900, 3)
    rows = [("F", 10, 1, 20, "d1"), ("X", 11, 0, 11, "d1"), ("X", 12, 0, 12, "d2"), ("Y", 13, 0, 13, "d2"),
            ("Y", 14, 0, 14, "d3"), ("Z", 15, 0, 15, "d3")]
    ev = graph_detector(case("Z"), registry=reg, tables=build(tx_rows(rows), reg))
    assert ev.hops_to_known_fraud == 3 and ev.known_fraud_neighbors_1hop == 0 and ev.known_fraud_neighbors_2hop == 0
    assert graph_detector(case("Y"), registry=reg, tables=build(tx_rows(rows), reg)).hops_to_known_fraud == 2


def test_fastrp_is_label_free_and_similarity_zero_without_fraud():
    reg = mk_registry("ieee", 900, 3)
    rows = [("A", 1, 0, 1, "d"), ("B", 2, 0, 2, "d"), ("C", 3, 0, 3, "d2"), ("A", 4, 0, 4, "d2")]
    proj = IeeeProjector(tx_rows(rows), P.caps)
    sg = proj.snapshot(900)
    e1 = fastrp_numpy(sg.und, 16, P.fastrp_weights, 42)
    e2 = fastrp_numpy(sg.und, 16, P.fastrp_weights, 42)
    assert np.allclose(e1, e2)
    assert (centroid_similarity(e1, np.zeros(len(e1), bool)) == 0).all()
    store = build(tx_rows(rows), reg)
    assert (store["ieee_S001"]["embedding_similarity_to_fraud"] == 0.0).all()


def test_batch_equals_single_lookup_and_snapshot_index_matches_registry():
    reg = mk_registry("ieee", 900, 4)
    rows = [("A", 100, 0, 100, "d"), ("B", 200, 1, 250, "d"), ("C", 1000, 0, 1000, "d")]
    store = build(tx_rows(rows), reg)
    q = pd.DataFrame({"entity_id": ["A", "B", "C", "NEW", "A"], "event_time": [1000, 1000, 1900, 2800, 3000]})
    b = batch_graph_features("ieee", q, reg, store)
    for i, r in q.iterrows():
        s = lookup_entity_graph_features("ieee", r.entity_id, int(r.event_time), reg, store)
        assert s["snapshot_id"] == b.loc[i, "snapshot_id"]
        for c in ("component_size", "known_fraud_neighbors_1hop", "pagerank", "in_degree"):
            assert s[c] == b.loc[i, f"g_{c}"]
        assert s["suspicious_pattern"] == b.loc[i, "g_suspicious_pattern"]
        assert s["entity_is_new"] == bool(b.loc[i, "g_entity_is_new"])
    ks = snapshot_index(reg, "ieee", q.event_time.to_numpy())
    for k, t in zip(ks, q.event_time):
        assert reg["ieee"]["snapshots"][k]["snapshot_id"] == get_snapshot_for_time("ieee", int(t), reg)["snapshot_id"]
