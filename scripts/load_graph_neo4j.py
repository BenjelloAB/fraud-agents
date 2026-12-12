from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.graph import loaders as L
from src.graph.schema import CONSTRAINTS_AND_INDEXES, verify_readonly_user

PARITY = ROOT / "reports" / "metrics" / "m3_graph_parity.json"
EXP = ROOT / "data" / "graph_exports"


def load_dotenv() -> None:
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", choices=["ieee", "paysim"])
    args = ap.parse_args()

    load_dotenv()

    report = json.loads(PARITY.read_text(encoding="utf-8")) if PARITY.exists() else {}
    expected = report.get("expected", {})

    todo = [
        ("ieee", L.IEEE_PLAN, L.IEEE_PARITY),
        ("paysim", L.PAYSIM_PLAN, L.PAYSIM_PARITY),
    ]
    if args.only is not None:
        todo = [t for t in todo if t[0] == args.only]

    if args.dry_run:
        rec = L.Recorder()
        for _, plan, _ in todo:
            L.apply_schema(rec, CONSTRAINTS_AND_INDEXES)
            L.run_plan(rec, plan, EXP)
        print("dry-run OK :", len(rec.calls), "requetes")
        return

    from neo4j import GraphDatabase

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD")
    if not password:
        raise RuntimeError("Variable d'environnement NEO4J_PASSWORD manquante.")

    parity = report.get("parity", {})
    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        with driver.session() as s:
            ex = L.neo4j_execute(s)
            L.apply_schema(ex, CONSTRAINTS_AND_INDEXES)
            for ds, plan, queries in todo:
                print("== chargement", ds)
                L.run_plan(ex, plan, EXP)
                parity[ds] = L.parity_check(s, queries, expected.get(ds, {}))
    finally:
        driver.close()

    report["parity"] = parity

    reader_pw = os.environ.get("NEO4J_READER_PASSWORD")
    if not reader_pw:
        report["readonly_user_verified"] = False
        report["readonly_user_error"] = "NEO4J_READER_PASSWORD manquante"
    else:
        rd = GraphDatabase.driver(uri, auth=("reader", reader_pw))
        try:
            r = verify_readonly_user(rd)
            report["readonly_user_verified"] = True if r is None else bool(r)
        except Exception as e:
            report["readonly_user_verified"] = False
            report["readonly_user_error"] = str(e)[:300]
        finally:
            rd.close()

    PARITY.parent.mkdir(parents=True, exist_ok=True)
    PARITY.write_text(json.dumps(report, indent=2), encoding="utf-8")

    bad = [
        (d, k)
        for d, v in parity.items()
        if isinstance(v, dict)
        for k, r in v.items()
        if isinstance(r, dict) and not r.get("ok", False)
    ]
    print(
        "parite :",
        "OK" if not bad else f"ECARTS {bad}",
        "| reader read-only :",
        report["readonly_user_verified"],
    )


if __name__ == "__main__":
    main()
    