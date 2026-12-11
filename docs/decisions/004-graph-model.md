# ADR 004 — Graph model, PaySim subset, supernode caps, snapshot cadence

Status: accepted (M3-Part 1). Decisions: D-02 (PaySim subset), D-13 (snapshot cadence).

## Context
The graph must expose relational fraud signals (shared devices, mule chains) to tools
without leaking future labels and without letting an LLM touch the database.

## IEEE-CIS proxy graph
IEEE-CIS has no customer id, so nodes are built from the `uid` proxy (ADR 003):
`Entity(uid)`, `Device(id)`, `EmailDomain(name)`, `Address(key)`, `Transaction(...)`.
Edges: `USED`, `USES_EMAIL`, `LOCATED_AT` (Entity -> attribute, property `first_seen`)
and `MADE` (Entity -> Transaction). The Entity/attribute subgraph is bipartite, so an
entity-to-entity distance of h hops is a path of length 2h.
Limitations: `uid` is a heuristic; wrong merges/splits create spurious or missing links.
Results are evidence about the proxy, not about real customers.

## PaySim subset (D-02)
Only `TRANSFER` and `CASH_OUT` are loaded: 100% of fraud is in these types and the
~6.4M-row full graph does not fit the 3 GB Neo4j container. `Account(id, is_merchant)`
nodes, `TRANSFER`/`CASH_OUT` edges with `tx_id, step, amount, label_time, is_fraud, split`.
PaySim is synthetic; graph results must never be presented as real-world performance.

## Anti-leakage in queries
Every read of `is_fraud` is guarded by `event_time/step < $as_of_time AND
label_time <= $as_of_time` (label_time = event_time + label_delay, ADR 001).
IEEE attribute links are traversed only when `first_seen < $as_of_time`, so a device
first seen after the decision time cannot create a link. Contract for Agent 3B:
the loader MUST populate `first_seen` on USED/USES_EMAIL/LOCATED_AT and `label_time`
on every Transaction / PaySim edge.

## Supernode caps
`EmailDomain: 500, Address: 200, Device: 100` (assumptions, sensitivity-tested in M10).
Attribute nodes above the cap are not linked by the loader (or flagged
`is_supernode=true`; queries skip flagged nodes). Without this, one popular email domain
merges most entities into a single WCC and destroys signal.

## Guardrails
No LLM-generated Cypher. Static, parameterized templates only; hops clamped 1..3
(pre-built 1/2/3-hop templates, never interpolated); `LIMIT` mandatory (default 50,
max 200); query timeout 300 ms; templates contain no write clauses (unit-tested).

## Read-only access
Intended: Neo4j user `reader` with role `fraud_reader` (`DENY WRITE`), see
`docker/neo4j/init.cypher`. CAVEAT: `docker-compose.yml` uses the Community `neo4j:5`
image; custom roles/privileges are Enterprise-only, so server-side enforcement is
unavailable there and `verify_readonly_user` will raise. Fallbacks on Community:
READ-mode sessions (`make_tx_runner`), write-free templates, and a dedicated user.
Decide: use an Enterprise dev license, or accept client-side enforcement and document it.

## Snapshot cadence (D-13)
IEEE: 604800 s (7 days). PaySim: 72 steps (3 simulated days). Graph features for a case
at time t come from the latest snapshot closed before t (built by Agent 3B), with
label visibility governed by label_time. Cadence is a config assumption, ablated in M10.

## Semantics notes
`known_fraud_neighbors_2hop` is cumulative (within <= 2 hops). `shared_entities_count`
is capped by `limit` (fraud neighbors are returned first). PaySim neighbors are
undirected; a "known fraud neighbor" is an account party to any labeled fraud edge.
