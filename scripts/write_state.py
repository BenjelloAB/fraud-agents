"""Regenerate docs/runbooks/STATE.md from reports/metrics/m0_data_verification.json."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
j = json.loads((ROOT / "reports/metrics/m0_data_verification.json").read_text())
i, p, n = j["ieee_cis"], j["paysim"], j.get("neo4j", {})
(ROOT / "docs/runbooks/STATE.md").write_text(f"""# STATE (attach this to every agent prompt)
## Done
- M0: repo skeleton, config loader, trace skeleton, tests, data verified, Neo4j + GDS check (status below)
## Key paths
- data/raw/ieee_cis/train_transaction.csv, train_identity.csv
- data/raw/paysim/{p['file']}
- data/interim/ieee_cis/*.parquet, data/interim/paysim/paysim.parquet
- configs/global.yaml, src/config.py, src/contracts/trace.py, src/observability/logger.py
- scripts/{{verify_data,make_interim,check_neo4j,write_state}}.py
## Key numbers (from m0_data_verification.json, commit {j.get('git_commit')})
- IEEE-CIS train: {i['transaction_rows']:,} rows, fraud {i['fraud_rate']:.4%}, span {i['span_days']} days, identity coverage {i['identity_coverage']:.1%}
- PaySim: {p['rows']:,} rows, fraud {p['fraud_rate']:.4%}, fraud only in {sorted(p['fraud_by_type'])}
- Neo4j: {n.get('status')}, GDS {n.get('gds_version')}
## Decisions
- D-16 own JSONL tracing. Others pending: docs/decisions/decision_register.md
## Next
- M1: EDA, uid study (D-04), label delay (D-03), time split, baseline
""", encoding="utf-8")
print("wrote docs/runbooks/STATE.md")
