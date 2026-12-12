
from __future__ import annotations
from pathlib import Path
import pandas as pd

BATCH = 5000
_S = str
IEEE_PLAN = [
    ("ieee_entities.csv", "UNWIND $rows AS row MERGE (:Entity {uid: row.uid})", {"uid": _S}),
    ("ieee_devices.csv", "UNWIND $rows AS row MERGE (:Device {id: row.id})", {"id": _S}),
    ("ieee_emails.csv", "UNWIND $rows AS row MERGE (:EmailDomain {name: row.name})", {"name": _S}),
    ("ieee_addresses.csv", "UNWIND $rows AS row MERGE (:Address {key: row.key})", {"key": _S}),
    ("ieee_transactions.csv",
     "UNWIND $rows AS row MERGE (t:Transaction {id: row.id}) "
     "SET t.amount=row.amount, t.event_time=row.event_time, t.label_time=row.label_time, "
     "t.is_fraud=row.is_fraud, t.split=row.split", {}),
    ("ieee_rel_used.csv",
     "UNWIND $rows AS row MATCH (e:Entity {uid: row.uid}) MATCH (d:Device {id: row.device_id}) "
     "MERGE (e)-[r:USED]->(d) SET r.first_seen=row.first_seen", {"uid": _S, "device_id": _S}),
    ("ieee_rel_email.csv",
     "UNWIND $rows AS row MATCH (e:Entity {uid: row.uid}) MATCH (m:EmailDomain {name: row.email}) "
     "MERGE (e)-[r:USES_EMAIL]->(m) SET r.first_seen=row.first_seen", {"uid": _S, "email": _S}),
    ("ieee_rel_addr.csv",
     "UNWIND $rows AS row MATCH (e:Entity {uid: row.uid}) MATCH (a:Address {key: row.addr}) "
     "MERGE (e)-[r:LOCATED_AT]->(a) SET r.first_seen=row.first_seen", {"uid": _S, "addr": _S}),
    ("ieee_rel_made.csv",
     "UNWIND $rows AS row MATCH (e:Entity {uid: row.uid}) MATCH (t:Transaction {id: row.tx_id}) "
     "MERGE (e)-[:MADE]->(t)", {"uid": _S}),
]
_REL = ("UNWIND $rows AS row MATCH (a:Account {{id: row.src}}) MATCH (b:Account {{id: row.dst}}) "
        "MERGE (a)-[r:{typ} {{tx_id: row.tx_id}}]->(b) "
        "SET r.step=row.step, r.amount=row.amount, r.label_time=row.label_time, r.is_fraud=row.is_fraud, r.split=row.split")
PAYSIM_PLAN = [
    ("paysim_accounts.csv", "UNWIND $rows AS row MERGE (a:Account {id: row.id}) SET a.is_merchant=row.is_merchant", {"id": _S}),
    ("paysim_transfers.csv", _REL.format(typ="TRANSFER"), {"src": _S, "dst": _S}),
    ("paysim_cashouts.csv", _REL.format(typ="CASH_OUT"), {"src": _S, "dst": _S}),
]
IEEE_PARITY = {
    "Entity": "MATCH (n:Entity) RETURN count(n) AS c", "Device": "MATCH (n:Device) RETURN count(n) AS c",
    "EmailDomain": "MATCH (n:EmailDomain) RETURN count(n) AS c", "Address": "MATCH (n:Address) RETURN count(n) AS c",
    "Transaction": "MATCH (n:Transaction) RETURN count(n) AS c",
    "fraud_tx": "MATCH (t:Transaction) WHERE t.is_fraud = 1 RETURN count(t) AS c",
    "rel_USED": "MATCH ()-[r:USED]->() RETURN count(r) AS c",
    "rel_USES_EMAIL": "MATCH ()-[r:USES_EMAIL]->() RETURN count(r) AS c",
    "rel_LOCATED_AT": "MATCH ()-[r:LOCATED_AT]->() RETURN count(r) AS c",
    "rel_MADE": "MATCH ()-[r:MADE]->() RETURN count(r) AS c",
}
PAYSIM_PARITY = {
    "Account": "MATCH (n:Account) RETURN count(n) AS c",
    "rel_TRANSFER": "MATCH ()-[r:TRANSFER]->() RETURN count(r) AS c",
    "rel_CASH_OUT": "MATCH ()-[r:CASH_OUT]->() RETURN count(r) AS c",
    "fraud_TRANSFER": "MATCH ()-[r:TRANSFER]->() WHERE r.is_fraud = 1 RETURN count(r) AS c",
    "fraud_CASH_OUT": "MATCH ()-[r:CASH_OUT]->() WHERE r.is_fraud = 1 RETURN count(r) AS c",
}


class Recorder:
    """Mode dry-run / tests sans Docker."""
    def __init__(self):
        self.calls = []

    def __call__(self, cypher, params):
        self.calls.append((cypher, params))


def neo4j_execute(session):
    return lambda q, p: session.execute_write(lambda tx: tx.run(q, **p).consume())


def apply_schema(execute, statements) -> None:
    for s in statements:
        execute(s, {})


def run_plan(execute, plan, export_dir, batch: int = BATCH) -> dict:
    stats = {}
    for fname, cypher, dtype in plan:
        n = 0
        for chunk in pd.read_csv(Path(export_dir) / fname, dtype=dtype, chunksize=batch):
            execute(cypher, {"rows": chunk.to_dict("records")})
            n += len(chunk)
        stats[fname] = n
        print(f"  {fname}: {n} lignes")
    return stats


def parity_check(session, queries: dict, expected: dict) -> dict:
    out = {}
    for k, q in queries.items():
        got = session.run(q).single()["c"]
        exp = expected.get(k)
        out[k] = {"neo4j": int(got), "expected": exp, "ok": exp is not None and int(got) == int(exp)}
    return out
