"""Offline tests for the guarded Cypher library (no Docker/Neo4j needed)."""
import re
from unittest.mock import MagicMock

import pytest
from neo4j.exceptions import ClientError

from src.graph import queries as q
from src.graph.schema import CONSTRAINTS_AND_INDEXES, verify_readonly_user


class Recorder:
    def __init__(self, responses=None):
        self.calls: list[tuple[str, dict]] = []
        self.responses = list(responses or [])

    def __call__(self, cypher, params):
        self.calls.append((cypher, params))
        return self.responses.pop(0) if self.responses else []


EVIL = "x'}) DETACH DELETE (n) //"


def _all_calls():
    r = Recorder()
    for h in (1, 2, 3):
        q.query_ieee_known_fraud_neighbors(r, EVIL, 1000, hops=h)
        q.query_paysim_known_fraud_neighbors(r, EVIL, 100, hops=h)
    q.query_paysim_mule_chain(r, EVIL, 100)
    return r.calls


@pytest.mark.parametrize("hops", [0, 4, -1, True, 2.0, "2"])
def test_bad_hops_rejected(hops):
    r = Recorder()
    with pytest.raises(ValueError):
        q.query_ieee_known_fraud_neighbors(r, "u", 10, hops=hops)
    with pytest.raises(ValueError):
        q.query_paysim_known_fraud_neighbors(r, "a", 10, hops=hops)
    assert r.calls == []  # nothing executed


@pytest.mark.parametrize("limit", [0, 201, 500, -5])
def test_bad_limit_rejected(limit):
    r = Recorder()
    with pytest.raises(ValueError):
        q.query_ieee_known_fraud_neighbors(r, "u", 10, limit=limit)
    with pytest.raises(ValueError):
        q.query_paysim_known_fraud_neighbors(r, "a", 10, limit=limit)
    with pytest.raises(ValueError):
        q.query_paysim_mule_chain(r, "a", 10, limit=limit)
    assert r.calls == []


def test_bad_mule_params_rejected():
    r = Recorder()
    for kw in ({"max_delay_steps": -1}, {"min_amount_ratio": 1.5}, {"min_amount_ratio": -0.1}):
        with pytest.raises(ValueError):
            q.query_paysim_mule_chain(r, "a", 10, **kw)
    assert r.calls == []


def test_every_cypher_is_time_guarded_and_parameterized():
    calls = _all_calls()
    assert len(calls) == 3 + 3 * 2 + 1
    for cypher, params in calls:
        assert "$as_of_time" in cypher
        assert "label_time <= $as_of_time" in cypher
        assert EVIL not in cypher and "DETACH" not in cypher
        assert "$entity_id" in cypher or "$account_id" in cypher
        assert EVIL in params.values()
        assert "LIMIT $limit" in cypher or "COUNT {" in cypher
        # never read is_fraud without a label_time guard in the same query
        assert cypher.count("is_fraud") <= cypher.count("label_time <= $as_of_time")


def test_templates_are_read_only():
    forbidden = re.compile(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD|FOREACH|CALL)\b")
    for t in q.ALL_TEMPLATES:
        assert not forbidden.search(t), t


def test_hops_dispatch_uses_static_templates():
    r = Recorder()
    q.query_ieee_known_fraud_neighbors(r, "u", 10, hops=3)
    assert "*2..6" in r.calls[0][0]
    q.query_paysim_known_fraud_neighbors(r, "a", 10, hops=1)
    assert "*1..1" in r.calls[1][0]


def test_ieee_result_parsing_and_empty():
    rows = [
        {"neighbor_id": "a", "hops": 1, "has_known_fraud": True},
        {"neighbor_id": "b", "hops": 2, "has_known_fraud": True},
        {"neighbor_id": "c", "hops": 1, "has_known_fraud": False},
    ]
    out = q.query_ieee_known_fraud_neighbors(Recorder([rows]), "u", 10)
    assert out["known_fraud_neighbors_1hop"] == 1
    assert out["known_fraud_neighbors_2hop"] == 2
    assert out["hops_to_known_fraud"] == 1
    assert out["shared_entities_count"] == 2
    empty = q.query_ieee_known_fraud_neighbors(Recorder(), "u", 10)
    assert empty["hops_to_known_fraud"] is None and empty["shared_entities_count"] == 0


def test_paysim_result_parsing():
    rows = [{"neighbor_id": "m", "hops": 2, "has_known_fraud": True}]
    deg = [{"in_degree": 17, "known_fraud_in_edges": 2}]
    out = q.query_paysim_known_fraud_neighbors(Recorder([rows, deg]), "a", 50)
    assert out["hops_to_known_fraud"] == 2 and out["in_degree"] == 17
    assert out["known_fraud_in_edges"] == 2
    assert q.query_paysim_known_fraud_neighbors(Recorder(), "a", 50)["in_degree"] == 0


def test_mule_chain_parsing():
    row = [{"chain_count": 2, "min_chain_delay_steps": 3, "chain_has_known_fraud": 1}]
    out = q.query_paysim_mule_chain(Recorder([row]), "a", 50)
    assert out == {"has_mule_chain": True, "min_chain_delay_steps": 3,
                   "chain_count": 2, "chain_has_known_fraud": True}
    none = q.query_paysim_mule_chain(
        Recorder([[{"chain_count": 0, "min_chain_delay_steps": None, "chain_has_known_fraud": None}]]), "a", 50)
    assert none["has_mule_chain"] is False and none["min_chain_delay_steps"] is None


def test_verify_readonly_user_ok_when_write_denied():
    driver = MagicMock()
    driver.session.return_value.__enter__.return_value.run.side_effect = ClientError("denied")
    assert verify_readonly_user(driver) is True


def test_verify_readonly_user_fails_when_write_succeeds():
    driver = MagicMock()  # run() succeeds -> write allowed
    with pytest.raises(AssertionError):
        verify_readonly_user(driver)


def test_schema_statements_cover_required_constraints():
    joined = "\n".join(CONSTRAINTS_AND_INDEXES)
    for name in ("entity_uid", "device_id", "email_name", "addr_key", "tx_id", "account_id"):
        assert f"CREATE CONSTRAINT {name} IF NOT EXISTS" in joined
    assert "(t:Transaction) ON (t.event_time)" in joined
    assert "(t:Transaction) ON (t.label_time)" in joined
