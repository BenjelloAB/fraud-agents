"""Graph schema statements, read-only user provisioning and verification (M3-Part 1).

Neo4j edition note: the docker-compose image `neo4j:5` is COMMUNITY. Custom roles /
privileges (DENY WRITE) are an ENTERPRISE feature. On Community, read-only is enforced
client-side (READ sessions + static, write-free query templates verified by unit tests);
`verify_readonly_user` will then (correctly) fail, telling you server-side enforcement
is absent. See docs/decisions/004-graph-model.md.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import BaseModel, model_validator

from src.config import load_yaml

CONSTRAINTS_AND_INDEXES: list[str] = [
    "CREATE CONSTRAINT entity_uid IF NOT EXISTS FOR (e:Entity) REQUIRE e.uid IS UNIQUE;",
    "CREATE CONSTRAINT device_id IF NOT EXISTS FOR (d:Device) REQUIRE d.id IS UNIQUE;",
    "CREATE CONSTRAINT email_name IF NOT EXISTS FOR (m:EmailDomain) REQUIRE m.name IS UNIQUE;",
    "CREATE CONSTRAINT addr_key IF NOT EXISTS FOR (a:Address) REQUIRE a.key IS UNIQUE;",
    "CREATE CONSTRAINT tx_id IF NOT EXISTS FOR (t:Transaction) REQUIRE t.id IS UNIQUE;",
    "CREATE CONSTRAINT account_id IF NOT EXISTS FOR (c:Account) REQUIRE c.id IS UNIQUE;",
    "CREATE INDEX tx_event_time IF NOT EXISTS FOR (t:Transaction) ON (t.event_time);",
    "CREATE INDEX tx_label_time IF NOT EXISTS FOR (t:Transaction) ON (t.label_time);",
    # PaySim edges carry the time properties used by every anti-leakage filter.
    "CREATE INDEX transfer_step IF NOT EXISTS FOR ()-[r:TRANSFER]-() ON (r.step);",
    "CREATE INDEX transfer_label_time IF NOT EXISTS FOR ()-[r:TRANSFER]-() ON (r.label_time);",
    "CREATE INDEX cashout_step IF NOT EXISTS FOR ()-[r:CASH_OUT]-() ON (r.step);",
    "CREATE INDEX cashout_label_time IF NOT EXISTS FOR ()-[r:CASH_OUT]-() ON (r.label_time);",
]

# Run against the `system` database (Enterprise). $reader_password is a Cypher parameter,
# never a literal: cypher-shell -d system --param "reader_password => '...'" -f ...
READONLY_USER_CYPHER: list[str] = [
    "CREATE ROLE fraud_reader IF NOT EXISTS;",
    "GRANT ACCESS ON DATABASE neo4j TO fraud_reader;",
    "GRANT MATCH {*} ON GRAPH neo4j NODE * TO fraud_reader;",
    "GRANT MATCH {*} ON GRAPH neo4j RELATIONSHIP * TO fraud_reader;",
    "DENY WRITE ON GRAPH neo4j TO fraud_reader;",
    "CREATE USER reader IF NOT EXISTS SET PASSWORD $reader_password CHANGE NOT REQUIRED;",
    "GRANT ROLE fraud_reader TO reader;",
]

WRITE_PROBE_CYPHER = "CREATE (:_WriteProbe {ts: timestamp()})"


class Guardrails(BaseModel):
    min_hops: int = 1
    max_hops: int = 3
    default_limit: int = 50
    max_limit: int = 200
    query_timeout_ms: int = 300

    @model_validator(mode="after")
    def _sane(self):
        if not (1 <= self.min_hops <= self.max_hops <= 3):
            raise ValueError("hops bounds must satisfy 1 <= min <= max <= 3")
        if not (1 <= self.default_limit <= self.max_limit <= 200):
            raise ValueError("limits must satisfy 1 <= default <= max <= 200")
        if self.query_timeout_ms <= 0:
            raise ValueError("query_timeout_ms must be > 0")
        return self


@lru_cache(maxsize=1)
def load_graph_config() -> dict[str, Any]:
    return load_yaml("graph")


def load_guardrails() -> Guardrails:
    return Guardrails(**load_graph_config()["guardrails"])


def apply_schema(driver, database: str | None = None) -> None:
    """Apply constraints/indexes (needs a WRITE-capable admin driver, not `reader`)."""
    with driver.session(database=database) as session:
        for stmt in CONSTRAINTS_AND_INDEXES:
            session.run(stmt).consume()


def verify_readonly_user(driver, database: str | None = None) -> bool:
    """Attempt a write with the given (reader) driver. Returns True iff Neo4j REFUSES it
    with ClientError. Raises AssertionError if the write succeeded (and tries to clean up)."""
    from neo4j.exceptions import ClientError

    try:
        with driver.session(database=database) as session:
            session.run(WRITE_PROBE_CYPHER).consume()
    except ClientError:
        return True
    # Write went through: the user is NOT read-only. Best-effort cleanup, then fail loudly.
    try:
        with driver.session(database=database) as session:
            session.run("MATCH (n:_WriteProbe) DELETE n").consume()
    except Exception:  # noqa: BLE001
        pass
    raise AssertionError("reader user was able to WRITE: read-only enforcement is missing")
