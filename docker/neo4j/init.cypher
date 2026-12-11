// Neo4j init for fraud-agents (M3). Run with cypher-shell, in two parts.
//
// 1) As admin, user DB (constraints + indexes):
//    cypher-shell -u neo4j -p "$NEO4J_PASSWORD" -d neo4j  (statements in part A)
// 2) As admin, system DB (read-only user; ENTERPRISE edition only):
//    cypher-shell -u neo4j -p "$NEO4J_PASSWORD" -d system \
//        --param "reader_password => '$NEO4J_READER_PASSWORD'"
//
// Use: cat docker/neo4j/init.cypher | cypher-shell ... (the :use lines switch DB).

:use neo4j;
// ---- Part A: constraints & indexes ----
CREATE CONSTRAINT entity_uid IF NOT EXISTS FOR (e:Entity) REQUIRE e.uid IS UNIQUE;
CREATE CONSTRAINT device_id IF NOT EXISTS FOR (d:Device) REQUIRE d.id IS UNIQUE;
CREATE CONSTRAINT email_name IF NOT EXISTS FOR (m:EmailDomain) REQUIRE m.name IS UNIQUE;
CREATE CONSTRAINT addr_key IF NOT EXISTS FOR (a:Address) REQUIRE a.key IS UNIQUE;
CREATE CONSTRAINT tx_id IF NOT EXISTS FOR (t:Transaction) REQUIRE t.id IS UNIQUE;
CREATE CONSTRAINT account_id IF NOT EXISTS FOR (c:Account) REQUIRE c.id IS UNIQUE;
CREATE INDEX tx_event_time IF NOT EXISTS FOR (t:Transaction) ON (t.event_time);
CREATE INDEX tx_label_time IF NOT EXISTS FOR (t:Transaction) ON (t.label_time);
CREATE INDEX transfer_step IF NOT EXISTS FOR ()-[r:TRANSFER]-() ON (r.step);
CREATE INDEX transfer_label_time IF NOT EXISTS FOR ()-[r:TRANSFER]-() ON (r.label_time);
CREATE INDEX cashout_step IF NOT EXISTS FOR ()-[r:CASH_OUT]-() ON (r.step);
CREATE INDEX cashout_label_time IF NOT EXISTS FOR ()-[r:CASH_OUT]-() ON (r.label_time);

:use system;
// ---- Part B: read-only user (Enterprise only; fails on Community) ----
CREATE ROLE fraud_reader IF NOT EXISTS;
GRANT ACCESS ON DATABASE neo4j TO fraud_reader;
GRANT MATCH {*} ON GRAPH neo4j NODE * TO fraud_reader;
GRANT MATCH {*} ON GRAPH neo4j RELATIONSHIP * TO fraud_reader;
DENY WRITE ON GRAPH neo4j TO fraud_reader;
CREATE USER reader IF NOT EXISTS SET PASSWORD $reader_password CHANGE NOT REQUIRED;
GRANT ROLE fraud_reader TO reader;
