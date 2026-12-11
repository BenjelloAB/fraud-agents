"""Guarded, parameterized Cypher library (M3-Part 1).

Rules enforced here (Golden Rules 3, 7):
  * NO LLM-generated Cypher; only the static templates below. Templates are assembled at
    import time from constants, never from runtime values.
  * Entity/account ids, as_of_time, limits and thresholds travel ONLY as $parameters.
  * hops clamped to 1..3 and dispatched to pre-built templates; limit clamped to 1..200.
  * Anti-leakage: every read of is_fraud is guarded by
      event_time/step < $as_of_time AND label_time <= $as_of_time.
  * Links (IEEE attribute edges) are only traversed if first_seen < $as_of_time.
  * All templates are read-only (verified by unit test) and run with a query timeout.

`tx_runner` is any callable `(cypher: str, params: dict) -> list[dict]`;
use `make_tx_runner(driver)` for a real read-only, timeout-bounded runner.
"""
from __future__ import annotations

from typing import Any, Callable

from src.graph.schema import load_guardrails

TxRunner = Callable[[str, dict], list]

_IEEE_LINKS = "USED|USES_EMAIL|LOCATED_AT"
_PAYSIM_LINKS = "TRANSFER|CASH_OUT"

# ---------------------------------------------------------------- templates (static)


def _ieee_template(hops: int) -> str:
    # Entity<->attribute graph is bipartite, so even-length paths 2..2h end on an Entity;
    # `hops` (entity-to-entity distance) = path length / 2.
    return f"""
MATCH p = (e:Entity {{uid: $entity_id}})-[:{_IEEE_LINKS}*2..{2 * hops}]-(n:Entity)
WHERE n <> e
  AND ALL(r IN relationships(p) WHERE r.first_seen < $as_of_time)
  AND ALL(x IN nodes(p) WHERE x:Entity OR coalesce(x.is_supernode, false) = false)
WITH n, min(length(p)) / 2 AS hops
WITH n, hops, EXISTS {{
    MATCH (n)-[:MADE]->(t:Transaction)
    WHERE t.event_time < $as_of_time AND t.label_time <= $as_of_time AND t.is_fraud = 1
}} AS has_known_fraud
RETURN n.uid AS neighbor_id, hops, has_known_fraud
ORDER BY has_known_fraud DESC, hops ASC, neighbor_id ASC
LIMIT $limit
""".strip()


def _paysim_template(hops: int) -> str:
    return f"""
MATCH p = (a:Account {{id: $account_id}})-[:{_PAYSIM_LINKS}*1..{hops}]-(n:Account)
WHERE n <> a
  AND ALL(r IN relationships(p) WHERE r.step < $as_of_time)
WITH n, min(length(p)) AS hops
WITH n, hops, EXISTS {{
    MATCH (n)-[f:{_PAYSIM_LINKS}]-()
    WHERE f.step < $as_of_time AND f.label_time <= $as_of_time AND f.is_fraud = 1
}} AS has_known_fraud
RETURN n.id AS neighbor_id, hops, has_known_fraud
ORDER BY has_known_fraud DESC, hops ASC, neighbor_id ASC
LIMIT $limit
""".strip()


IEEE_NEIGHBOR_TEMPLATES: dict[int, str] = {h: _ieee_template(h) for h in (1, 2, 3)}
PAYSIM_NEIGHBOR_TEMPLATES: dict[int, str] = {h: _paysim_template(h) for h in (1, 2, 3)}

PAYSIM_IN_DEGREE_QUERY = """
MATCH (a:Account {id: $account_id})
RETURN
  COUNT { MATCH (s:Account)-[r:TRANSFER|CASH_OUT]->(a) WHERE r.step < $as_of_time } AS in_degree,
  COUNT { MATCH (s:Account)-[r:TRANSFER|CASH_OUT]->(a)
          WHERE r.step < $as_of_time AND r.label_time <= $as_of_time AND r.is_fraud = 1
  } AS known_fraud_in_edges
""".strip()

PAYSIM_MULE_CHAIN_QUERY = """
MATCH (src:Account)-[t:TRANSFER]->(a:Account {id: $account_id})-[c:CASH_OUT]->(dst:Account)
WHERE t.step <= c.step AND c.step < $as_of_time
  AND c.step - t.step <= $max_delay_steps
  AND c.amount >= $min_amount_ratio * t.amount
WITH t, c ORDER BY c.step DESC, t.step DESC LIMIT $limit
RETURN count(*) AS chain_count,
       min(c.step - t.step) AS min_chain_delay_steps,
       max(CASE WHEN (t.label_time <= $as_of_time AND t.is_fraud = 1)
                  OR (c.label_time <= $as_of_time AND c.is_fraud = 1)
                THEN 1 ELSE 0 END) AS chain_has_known_fraud
""".strip()

ALL_TEMPLATES: list[str] = [
    *IEEE_NEIGHBOR_TEMPLATES.values(),
    *PAYSIM_NEIGHBOR_TEMPLATES.values(),
    PAYSIM_IN_DEGREE_QUERY,
    PAYSIM_MULE_CHAIN_QUERY,
]

# ---------------------------------------------------------------- validation


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def _validate_common(ident: Any, as_of_time: Any, limit: Any, id_name: str) -> None:
    g = load_guardrails()
    if not isinstance(ident, str) or not ident:
        raise ValueError(f"{id_name} must be a non-empty string")
    if not _is_int(as_of_time) or as_of_time < 0:
        raise ValueError("as_of_time must be a non-negative int")
    if not _is_int(limit) or not (1 <= limit <= g.max_limit):
        raise ValueError(f"limit must be an int in 1..{g.max_limit}")


def _validate_hops(hops: Any) -> int:
    g = load_guardrails()
    if not _is_int(hops) or not (g.min_hops <= hops <= g.max_hops):
        raise ValueError(f"hops must be an int in {g.min_hops}..{g.max_hops}")
    return hops


def _summarize_neighbors(rows: list[dict], hops_requested: int) -> dict:
    fraud = [r for r in rows if r.get("has_known_fraud")]
    return {
        "known_fraud_neighbors_1hop": sum(1 for r in fraud if r["hops"] <= 1),
        # cumulative: fraud neighbors within <= 2 hops (>= 1hop count by construction)
        "known_fraud_neighbors_2hop": sum(1 for r in fraud if r["hops"] <= 2),
        "hops_to_known_fraud": min((r["hops"] for r in fraud), default=None),
        "neighbors_returned": len(rows),
        "hops_requested": hops_requested,
    }


# ---------------------------------------------------------------- public API


def query_ieee_known_fraud_neighbors(
    tx_runner: TxRunner, entity_id: str, as_of_time: int, hops: int = 2, limit: int = 50
) -> dict:
    """Entities linked to `entity_id` via shared Device/Email/Address (<= hops entity hops)
    that own a fraud transaction already LABELED at as_of_time.

    Returns known_fraud_neighbors_1hop, known_fraud_neighbors_2hop (cumulative <=2 hops),
    hops_to_known_fraud (None if none), shared_entities_count (distinct 1-hop entities
    among returned rows; truncated by `limit`, fraud neighbors are returned first).
    """
    _validate_common(entity_id, as_of_time, limit, "entity_id")
    hops = _validate_hops(hops)
    rows = tx_runner(
        IEEE_NEIGHBOR_TEMPLATES[hops],
        {"entity_id": entity_id, "as_of_time": as_of_time, "limit": limit},
    )
    out = _summarize_neighbors(rows, hops)
    out["shared_entities_count"] = sum(1 for r in rows if r["hops"] <= 1)
    return out


def query_paysim_known_fraud_neighbors(
    tx_runner: TxRunner, account_id: str, as_of_time: int, hops: int = 2, limit: int = 50
) -> dict:
    """Accounts within <= hops (undirected, edges with step < as_of_time) that are party
    to a known (labeled by as_of_time) fraud edge. Also returns in_degree and
    known_fraud_in_edges for `account_id` at as_of_time."""
    _validate_common(account_id, as_of_time, limit, "account_id")
    hops = _validate_hops(hops)
    params = {"account_id": account_id, "as_of_time": as_of_time, "limit": limit}
    rows = tx_runner(PAYSIM_NEIGHBOR_TEMPLATES[hops], params)
    deg = tx_runner(PAYSIM_IN_DEGREE_QUERY, {"account_id": account_id, "as_of_time": as_of_time})
    out = _summarize_neighbors(rows, hops)
    out["in_degree"] = int(deg[0]["in_degree"]) if deg else 0
    out["known_fraud_in_edges"] = int(deg[0]["known_fraud_in_edges"]) if deg else 0
    return out


def query_paysim_mule_chain(
    tx_runner: TxRunner,
    account_id: str,
    as_of_time: int,
    max_delay_steps: int = 24,
    min_amount_ratio: float = 0.70,
    limit: int = 20,
) -> dict:
    """(src)-[t:TRANSFER]->(account)-[c:CASH_OUT]->(dst) with t.step <= c.step < as_of_time,
    c.step - t.step <= max_delay_steps and c.amount >= min_amount_ratio * t.amount.
    (No `hops` parameter: the pattern is a fixed 2-edge chain.)"""
    _validate_common(account_id, as_of_time, limit, "account_id")
    if not _is_int(max_delay_steps) or max_delay_steps < 0:
        raise ValueError("max_delay_steps must be a non-negative int")
    if not isinstance(min_amount_ratio, (int, float)) or isinstance(min_amount_ratio, bool) \
            or not (0.0 <= min_amount_ratio <= 1.0):
        raise ValueError("min_amount_ratio must be a number in [0, 1]")
    rows = tx_runner(
        PAYSIM_MULE_CHAIN_QUERY,
        {
            "account_id": account_id,
            "as_of_time": as_of_time,
            "max_delay_steps": max_delay_steps,
            "min_amount_ratio": float(min_amount_ratio),
            "limit": limit,
        },
    )
    row = rows[0] if rows else {}
    count = int(row.get("chain_count") or 0)
    delay = row.get("min_chain_delay_steps")
    return {
        "has_mule_chain": count > 0,
        "min_chain_delay_steps": int(delay) if (count > 0 and delay is not None) else None,
        "chain_count": count,
        "chain_has_known_fraud": bool(row.get("chain_has_known_fraud") or 0),
    }


# ---------------------------------------------------------------- real runner


def make_tx_runner(driver, database: str | None = None, timeout_ms: int | None = None) -> TxRunner:
    """Read-only, timeout-bounded runner for a neo4j driver (use the `reader` user)."""
    import neo4j

    timeout_ms = timeout_ms or load_guardrails().query_timeout_ms

    def run(cypher: str, params: dict) -> list[dict]:
        def work(tx):
            return [r.data() for r in tx.run(neo4j.Query(cypher, timeout=timeout_ms / 1000.0), params)]

        with driver.session(database=database, default_access_mode=neo4j.READ_ACCESS) as s:
            return s.execute_read(work)

    return run
