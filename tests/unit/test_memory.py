"""CaseStore + retrieval tests (time safety, idempotence, selective labels, retrievers)."""
import numpy as np
import pytest

from src.contracts.schemas import BehaviorEvidence, Case, CaseRecord, GraphEvidence, SimilarCasesCard
from src.memory.retrieval import (Query, evaluate_retrieval, pool_from_rows, query_from_case,
                                  retrieve_similar_cases)
from src.memory.schema import label_policy, time_bucket, vector_from_evidence
from src.memory.store import CaseStore


def rec(cid, entity="E1", event=100, decision=101, label_time=None, label=None, dataset="ieee"):
    return CaseRecord(case_id=cid, dataset=dataset, transaction_id="T" + cid, entity_id=entity,
                      event_time=event, decision_time=decision, label_time=label_time, analyst_label=label)


def case(cid="Q", entity="E9", cp=None, t=1000, dataset="ieee", amount=50.0):
    return Case(case_id=cid, dataset=dataset, transaction_id="T" + cid, entity_id=entity,
                counterparty_id=cp, amount=amount, event_time=t)


def beh(p=0.5, v=1):
    return BehaviorEvidence(entity_id="x", velocity_1h=v, velocity_24h=v + 1, velocity_7d=v + 2,
                            anomaly_score=p, behavior_prob=p, as_of_time=0)


def test_time_safety_label_not_visible_before_label_time():
    s = CaseStore(":memory:")
    s.upsert_case(rec("A", event=100, decision=101, label_time=500, label=1), action="BLOCK")
    c = case(t=600)
    assert retrieve_similar_cases(c, 499, s).items == []
    got = retrieve_similar_cases(c, 500, s)
    assert [i.case_id for i in got.items] == ["A"] and got.items[0].label == "fraud"
    assert len(s.get_labeled_cases_as_of("ieee", 499)) == 0 and len(s.get_labeled_cases_as_of("ieee", 500)) == 1


def test_strict_boundaries_and_dataset_isolation():
    s = CaseStore(":memory:")
    s.upsert_case(rec("A", decision=101, label_time=500, label=1))
    s.upsert_case(rec("B", decision=500, label_time=500, label=0))          # decision_time == as_of -> hidden
    s.upsert_case(rec("C", decision=101, label_time=None))                  # unlabeled -> hidden
    s.upsert_case(rec("D", decision=101, label_time=500, label=1, dataset="paysim"))
    ids = {r.case_id for r in s.get_labeled_cases_as_of("ieee", 500)}
    assert ids == {"A"}
    assert {r.case_id for r in s.get_labeled_cases_as_of("ieee", 501)} == {"A", "B"}


def test_upsert_is_idempotent_and_never_erases_labels():
    s = CaseStore(":memory:")
    s.upsert_case(rec("A"))
    s.record_label("A", 1, 700, "analyst_review", "an1", authenticated=True)
    s.upsert_case(rec("A"), counterparty_id="CP")                           # re-upsert unlabeled record
    n = s.conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    row = s.conn.execute("SELECT * FROM cases WHERE case_id='A'").fetchone()
    assert n == 1 and row["analyst_label"] == 1 and row["label_time"] == 700 and row["counterparty_id"] == "CP"


def test_record_label_requires_authentication_and_validates():
    s = CaseStore(":memory:", allowed_analysts={"an1"})
    s.upsert_case(rec("A", decision=101))
    with pytest.raises(PermissionError):
        s.record_label("A", 1, 700, "analyst_review", "an1")
    with pytest.raises(PermissionError):
        s.record_label("A", 1, 700, "analyst_review", "mallory", authenticated=True)
    for bad in (dict(label=2), dict(source="x"), dict(label_time=50), dict(label_time=-1)):
        kw = dict(case_id="A", label=1, label_time=700, source="analyst_review", analyst_id="an1", authenticated=True)
        kw.update(bad)
        with pytest.raises(ValueError):
            s.record_label(**kw)
    with pytest.raises(KeyError):
        s.record_label("ZZZ", 1, 700, "analyst_review", "an1", authenticated=True)
    assert s.label_history("A") == [] and s.get_labeled_cases_as_of("ieee", 10**6) == []


def test_relabel_hides_case_from_earlier_asof_instead_of_leaking_newer_label():
    s = CaseStore(":memory:")
    s.upsert_case(rec("A", decision=101))
    s.record_label("A", 0, 300, "analyst_review", "an1", authenticated=True)
    s.record_label("A", 1, 900, "chargeback_delayed", "an1", authenticated=True)     # later correction
    assert [r.analyst_label for r in s.get_labeled_cases_as_of("ieee", 1000)] == [1]
    assert s.get_labeled_cases_as_of("ieee", 500) == []                              # never shows label 1 early
    s.record_label("A", 0, 400, "analyst_review", "an1", authenticated=True)         # out-of-order, older
    assert [r.analyst_label for r in s.get_labeled_cases_as_of("ieee", 1000)] == [1]
    assert len(s.label_history("A")) == 3                                            # audit keeps everything


def test_label_history_is_append_only():
    import sqlite3
    s = CaseStore(":memory:")
    s.upsert_case(rec("A"))
    s.record_label("A", 1, 700, "analyst_review", "an1", authenticated=True)
    with pytest.raises(sqlite3.DatabaseError):
        s.conn.execute("UPDATE label_history SET label=0")
    with pytest.raises(sqlite3.DatabaseError):
        s.conn.execute("DELETE FROM label_history")


def test_graph_neighborhood_matches_entity_counterparty_component_and_is_time_safe():
    s = CaseStore(":memory:")
    s.upsert_case(rec("same_entity", entity="E9", label_time=300, label=1))
    s.upsert_case(rec("flowed_to_me", entity="X", label_time=300, label=1), counterparty_id="E9")
    s.upsert_case(rec("same_cp", entity="Y", label_time=300, label=0), counterparty_id="CP1")
    s.upsert_case(rec("unrelated", entity="Z", label_time=300, label=0))
    s.upsert_case(rec("future", entity="E9", label_time=5000, label=1))
    c = case(entity="E9", cp="CP1")
    card = retrieve_similar_cases(c, 1000, s, mode="graph_neighborhood", k=5)
    got = {i.case_id: i for i in card.items}
    assert set(got) == {"same_entity", "flowed_to_me", "same_cp"}
    assert "entity_id" in got["same_entity"].matched_fields and "counterparty_id" in got["same_cp"].matched_fields
    assert got["same_entity"].similarity > got["same_cp"].similarity


def test_component_match_and_feature_knn_orders_by_similarity_and_excludes_self():
    s = CaseStore(":memory:")
    g = lambda comp: GraphEvidence(entity_id="e", component_id=comp, snapshot_id="S", as_of_time=0)
    near = rec("near", entity="A", label_time=300, label=1).model_copy(update={"behavior_evidence": beh(0.9)})
    far = rec("far", entity="B", label_time=300, label=0).model_copy(update={"behavior_evidence": beh(0.05)})
    s.upsert_case(near, amount=50.0); s.upsert_case(far, amount=50.0)
    s.upsert_case(rec("self", entity="C", label_time=300, label=1).model_copy(update={"behavior_evidence": beh(0.9)}), amount=50.0)
    q = case(cid="self", entity="Q")
    card = retrieve_similar_cases(q, 1000, s, behavior=beh(0.88), mode="feature_knn", k=3)
    assert [i.case_id for i in card.items][0] == "near" and "self" not in {i.case_id for i in card.items}
    assert card.items[0].similarity > card.items[1].similarity
    s.upsert_case(rec("comp", entity="D", label_time=300, label=1).model_copy(
        update={"graph_evidence": g("S_C7")}))
    card = retrieve_similar_cases(case(entity="Q2"), 1000, s, graph=g("S_C7"), mode="graph_neighborhood")
    assert [i.case_id for i in card.items] == ["comp"] and card.items[0].matched_fields == ["component_id"]


def test_hybrid_empty_store_and_card_contract():
    s = CaseStore(":memory:")
    card = retrieve_similar_cases(case(), 1000, s)
    assert isinstance(card, SimilarCasesCard) and card.items == [] and card.retriever == "hybrid"
    with pytest.raises(ValueError):
        retrieve_similar_cases(case(), 1000, s, k=0)
    with pytest.raises(ValueError):
        retrieve_similar_cases(case(), 1000, s, mode="nope")


def test_time_bucket_and_label_policy():
    assert time_bucket(2 * 86400 + 5, "ieee") == "2d_ago" and time_bucket(7200, "ieee") == "2h_ago"
    assert time_bucket(48, "paysim") == "2d_ago" and time_bucket(5, "paysim") == "5h_ago"
    rng = np.random.default_rng(0)
    assert label_policy("BLOCK", 100, "ieee", 604800, rng) == (100 + 4 * 3600, "analyst_review")
    outs = [label_policy("APPROVE", 100, "paysim", 72, rng) for _ in range(5000)]
    audits = [o for o in outs if o[1] == "random_audit"]
    assert 0.003 < len(audits) / 5000 < 0.02 and all(o[0] == 104 for o in audits)
    assert all(o == (172, "chargeback_delayed") for o in outs if o[1] != "random_audit")


def test_evaluator_visibility_equals_sql_visibility():
    rng = np.random.default_rng(1)
    s = CaseStore(":memory:")
    for i in range(300):
        d = int(rng.integers(0, 1000))
        s.upsert_case(rec(f"c{i}", entity=f"e{i % 20}", event=d, decision=d,
                          label_time=None if i % 7 == 0 else d + int(rng.integers(0, 400)), label=int(i % 3 == 0)))
    pool = pool_from_rows(s.get_labeled_rows_as_of("ieee", 10**9), "ieee")
    for t in (0, 1, 50, 400, 777, 1500):
        sql = {r.case_id for r in s.get_labeled_cases_as_of("ieee", t)}
        assert set(pool.ids[pool.visible(t)].tolist()) == sql
    qs = [(query_from_case(case(cid=f"q{j}", entity=f"e{j}"), None, None), 900, j % 2) for j in range(10)]
    out = evaluate_retrieval(pool, qs, k=3)
    assert set(out) == {"feature_knn", "graph_neighborhood", "hybrid"}
    assert out["graph_neighborhood"]["coverage"] > 0 and 0 <= out["hybrid"]["precision_at_3"] <= 1


def test_vector_groups_are_nan_when_evidence_absent():
    v = vector_from_evidence(None, None, 10.0)
    assert v["log_amount"] is not None and all(x is None for k, x in v.items() if k != "log_amount")
