# STATE (attach this to every agent prompt)
## Done
- M0: repo skeleton, config loader, trace skeleton, tests, data verified, Neo4j + GDS check (status below)
## Key paths
- data/raw/ieee_cis/train_transaction.csv, train_identity.csv
- data/raw/paysim/PS_20174392719_1491204439457_log.csv
- data/interim/ieee_cis/*.parquet, data/interim/paysim/paysim.parquet
- configs/global.yaml, src/config.py, src/contracts/trace.py, src/observability/logger.py
- scripts/{verify_data,make_interim,check_neo4j,write_state}.py
## Key numbers (from m0_data_verification.json, commit 0154f0c)
- IEEE-CIS train: 590,540 rows, fraud 3.4990%, span 182.0 days, identity coverage 24.4%
- PaySim: 6,362,620 rows, fraud 0.1291%, fraud only in ['CASH_OUT', 'TRANSFER']
- Neo4j: not checked yet (run `make neo4j-check` on the local machine), GDS None
## Decisions
- D-16 own JSONL tracing. Others pending: docs/decisions/decision_register.md
## Next
- M1: EDA, uid study (D-04), label delay (D-03), time split, baseline
