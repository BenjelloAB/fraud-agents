"""fraud-graph MCP server: read-only, parameterized graph access.

Tools (LLM decides): graph_neighborhood, component_summary, known_fraud_neighbors
Resources (host decides): policy://cost-matrix, policy://rules
Prompts (user decides): /explain_case, /review_queue_summary

Server-side enforcement (never trust the client): hops clamped 1..3, limit<=200,
no raw Cypher/SQL parameter, as_of_time mandatory, read-only Neo4j user.
ASSUMPTION: tx_runner is a callable (cypher: str, params: dict) -> list[dict],
the same interface src/graph/queries.py uses. Adapt `make_neo4j_runner` if yours differs.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from src.graph import queries as Q

from . import MCPServerBase

ROOT = Path(__file__).resolve().parents[3]
DATASETS = ["ieee", "paysim"]

_IEEE_COMPONENT = (
    "MATCH (e:Entity {uid: $entity_id})-[:USED|USES_EMAIL|LOCATED_AT]->(s)"
    "<-[:USED|USES_EMAIL|LOCATED_AT]-(o:Entity) WHERE o.uid <> $entity_id "
    "WITH DISTINCT o LIMIT $limit "
    "OPTIONAL MATCH (o)-[:MADE]->(t:Transaction) "
    "WHERE t.event_time < $as_of_time AND t.label_time <= $as_of_time AND t.is_fraud = 1 "
    "RETURN count(DISTINCT o) AS neighbors, "
    "count(DISTINCT CASE WHEN t IS NULL THEN NULL ELSE o END) AS fraud_neighbors"
)


def make_neo4j_runner() -> Callable[[str, dict], list[dict]]:
    """Read-only runner. Uses the `reader` user (NEO4J_READER_USER/PASSWORD)."""
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
                                  auth=(os.environ.get("NEO4J_READER_USER", "reader"),
                                        os.environ.get("NEO4J_READER_PASSWORD", "")))

    def run(cypher: str, params: dict) -> list[dict]:
        with driver.session(default_access_mode="READ") as s:
            return [r.data() for r in s.run(cypher, params, timeout=0.3)]

    return run


class GraphServer(MCPServerBase):
    name = "fraud-graph-server"

    def __init__(self, tx_runner: Callable[[str, dict], list[dict]] | None = None) -> None:
        super().__init__()
        self._runner = tx_runner
        common = {
            "dataset": {"type": "string", "enum": DATASETS},
            "entity_id": {"type": "string"},
            "as_of_time": {"type": "integer"},
        }
        self.add_tool(
            "known_fraud_neighbors",
            "Count confirmed-fraud neighbours of an entity/account within 1-3 hops, using only "
            "labels known at as_of_time (label_time <= as_of_time). Read-only. Returns counts, never free text.",
            {"type": "object", "properties": {**common, "hops": {"type": "integer"}, "limit": {"type": "integer"}},
             "required": ["dataset", "entity_id", "as_of_time"]}, self._known_fraud)
        self.add_tool(
            "graph_neighborhood",
            "Summarise the leakage-safe neighbourhood of an entity/account (known-fraud neighbours, "
            "in-degree, mule-chain flag for paysim). Hops clamped to 1..3, limit to 200. Read-only.",
            {"type": "object", "properties": {**common, "hops": {"type": "integer"}, "limit": {"type": "integer"}},
             "required": ["dataset", "entity_id", "as_of_time"]}, self._neighborhood)
        self.add_tool(
            "component_summary",
            "Shared-attribute cluster size and known-fraud share for an IEEE entity (devices/emails/addresses), "
            "evaluated strictly before as_of_time. Read-only.",
            {"type": "object", "properties": {"entity_id": {"type": "string"}, "as_of_time": {"type": "integer"},
                                              "limit": {"type": "integer"}},
             "required": ["entity_id", "as_of_time"]}, self._component)
        self.add_resource("policy://cost-matrix", lambda: (ROOT / "configs" / "cost_matrix.yaml").read_text(encoding="utf-8"))
        self.add_resource("policy://rules", lambda: (
            "1. LLM never computes scores. 2. Parameterized Cypher only, hops 1..3, LIMIT<=200. "
            "3. Fraud labels usable only if label_time <= as_of_time. 4. HOLD/BLOCK require human review."))
        self.add_prompt("explain_case", "Explain a case from its evidence cards", ["case_id"],
                        "Explain case {case_id} using only its typed evidence cards. Cite field names. Do not invent numbers.")
        self.add_prompt("review_queue_summary", "Summarise the pending review queue", ["max_items"],
                        "Summarise up to {max_items} pending HOLD/BLOCK cases by expected exposure.")

    def _rn(self) -> Callable[[str, dict], list[dict]]:
        if self._runner is None:
            self._runner = make_neo4j_runner()
        return self._runner

    @staticmethod
    def _clamp(hops: int, limit: int) -> None:
        if not 1 <= hops <= 3:
            raise ValueError("hops must be within 1..3")
        if not 1 <= limit <= 200:
            raise ValueError("limit must be within 1..200")

    def _known_fraud(self, dataset: str, entity_id: str, as_of_time: int, hops: int = 2, limit: int = 50) -> dict:
        self._clamp(hops, limit)
        fn = Q.query_ieee_known_fraud_neighbors if dataset == "ieee" else Q.query_paysim_known_fraud_neighbors
        return fn(self._rn(), entity_id, as_of_time, hops=hops, limit=limit)

    def _neighborhood(self, dataset: str, entity_id: str, as_of_time: int, hops: int = 2, limit: int = 50) -> dict:
        out = {"dataset": dataset, "as_of_time": as_of_time,
               **self._known_fraud(dataset, entity_id, as_of_time, hops, limit)}
        if dataset == "paysim":
            out.update(Q.query_paysim_mule_chain(self._rn(), entity_id, as_of_time))
        return out

    def _component(self, entity_id: str, as_of_time: int, limit: int = 50) -> dict:
        self._clamp(1, limit)
        rows = self._rn()(_IEEE_COMPONENT, {"entity_id": entity_id, "as_of_time": as_of_time, "limit": limit})
        r = rows[0] if rows else {"neighbors": 0, "fraud_neighbors": 0}
        n = int(r["neighbors"]) + 1
        return {"component_size_lower_bound": n, "known_fraud_neighbors": int(r["fraud_neighbors"]),
                "known_fraud_ratio": round(int(r["fraud_neighbors"]) / n, 4)}


if __name__ == "__main__":
    GraphServer().serve_stdio()
