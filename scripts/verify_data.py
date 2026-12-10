"""M0 data verification -> reports/metrics/m0_data_verification.json (+ markdown twin).
Data only. Neo4j is checked separately by scripts/check_neo4j.py (it runs on the local machine)."""
from __future__ import annotations
import json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_global

REFERENCE = {"ieee_train_rows": 590_540, "paysim_rows": 6_362_620, "paysim_frauds": 8_213}


def parquet_rows(p: Path):
    if not p.exists():
        return None
    import pyarrow.parquet as pq
    return int(pq.ParquetFile(p).metadata.num_rows)


def ieee(raw: Path, interim: Path) -> dict:
    tx_p, id_p = raw / "train_transaction.csv", raw / "train_identity.csv"
    tx_cols = pd.read_csv(tx_p, nrows=0).columns.tolist()
    id_cols = pd.read_csv(id_p, nrows=0).columns.tolist()
    tx = pd.read_csv(tx_p, usecols=["TransactionID", "isFraud", "TransactionDT"])
    ids = pd.read_csv(id_p, usecols=["TransactionID"])
    return {
        "transaction_rows": int(len(tx)), "identity_rows": int(len(ids)),
        "fraud_rate": float(tx.isFraud.mean()), "fraud_count": int(tx.isFraud.sum()),
        "duplicate_transaction_ids": int(tx.TransactionID.duplicated().sum()),
        "identity_coverage": float(tx.TransactionID.isin(ids.TransactionID).mean()),
        "transaction_dt_min": int(tx.TransactionDT.min()),
        "transaction_dt_max": int(tx.TransactionDT.max()),
        "span_days": round((int(tx.TransactionDT.max()) - int(tx.TransactionDT.min())) / 86400, 1),
        "n_columns_transaction": len(tx_cols), "n_columns_identity": len(id_cols),
        "columns_transaction": tx_cols, "columns_identity": id_cols,
        "interim_rows_transaction": parquet_rows(interim / "ieee_cis" / "train_transaction.parquet"),
        "interim_rows_identity": parquet_rows(interim / "ieee_cis" / "train_identity.parquet"),
    }


def paysim(raw: Path, interim: Path) -> dict:
    csv = sorted(raw.glob("*.csv"))[0]
    cols = pd.read_csv(csv, nrows=0).columns.tolist()
    df = pd.read_csv(csv, usecols=["step", "type", "isFraud", "isFlaggedFraud"])
    return {
        "file": csv.name, "rows": int(len(df)),
        "fraud_rate": float(df.isFraud.mean()), "fraud_count": int(df.isFraud.sum()),
        "step_min": int(df.step.min()), "step_max": int(df.step.max()),
        "rows_by_type": {k: int(v) for k, v in df.type.value_counts().items()},
        "fraud_by_type": {k: int(v) for k, v in df[df.isFraud == 1].type.value_counts().items()},
        "is_flagged_fraud_count": int(df.isFlaggedFraud.sum()),
        "columns": cols,
        "interim_rows": parquet_rows(interim / "paysim" / "paysim.parquet"),
    }


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"


if __name__ == "__main__":
    cfg = load_global()
    interim = ROOT / cfg.paths["interim"]
    dest = ROOT / cfg.paths["reports"] / "metrics" / "m0_data_verification.json"
    old = json.loads(dest.read_text()) if dest.exists() else {}

    i = ieee(ROOT / cfg.paths["raw_ieee"], interim)
    p = paysim(ROOT / cfg.paths["raw_paysim"], interim)
    expectations = {
        "ieee_rows_about_590k": 580_000 <= i["transaction_rows"] <= 600_000,
        "ieee_fraud_about_3_5pct": 0.03 <= i["fraud_rate"] <= 0.04,
        "ieee_no_duplicate_ids": i["duplicate_transaction_ids"] == 0,
        "paysim_rows_about_6_36M": 6_300_000 <= p["rows"] <= 6_400_000,
        "paysim_fraud_about_0_13pct": 0.001 <= p["fraud_rate"] <= 0.0016,
        "paysim_fraud_only_transfer_cashout": set(p["fraud_by_type"]) <= {"TRANSFER", "CASH_OUT"},
        "interim_ieee_rows_match_raw": (None if i["interim_rows_transaction"] is None
                                        else i["interim_rows_transaction"] == i["transaction_rows"]),
        "interim_paysim_rows_match_raw": (None if p["interim_rows"] is None
                                          else p["interim_rows"] == p["rows"]),
    }
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(), "git_commit": git_commit(),
        "ieee_cis": i, "paysim": p,
        "reference_values_informational": {
            "ieee_rows_diff": i["transaction_rows"] - REFERENCE["ieee_train_rows"],
            "paysim_rows_diff": p["rows"] - REFERENCE["paysim_rows"],
            "paysim_fraud_diff": p["fraud_count"] - REFERENCE["paysim_frauds"],
        },
        "expectations_met": expectations,
        "neo4j": old.get("neo4j", {"status": "not checked yet (run `make neo4j-check` on the local machine)"}),
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2, default=str))

    twin = ROOT / cfg.paths["reports"] / "eda" / "00_data_verification.md"
    twin.parent.mkdir(parents=True, exist_ok=True)
    twin.write_text(
        "# M0 data verification (auto-generated)\n\n"
        f"Generated {out['generated_at']} at commit `{out['git_commit']}`.\n\n"
        "| Dataset | Rows | Fraud rate | Fraud count |\n|---|---|---|---|\n"
        f"| IEEE-CIS train_transaction | {i['transaction_rows']:,} | {i['fraud_rate']:.4%} | {i['fraud_count']:,} |\n"
        f"| PaySim | {p['rows']:,} | {p['fraud_rate']:.4%} | {p['fraud_count']:,} |\n\n"
        f"IEEE-CIS: {i['n_columns_transaction']} transaction columns, {i['n_columns_identity']} identity columns, "
        f"identity coverage {i['identity_coverage']:.1%}, span {i['span_days']} days.\n\n"
        f"PaySim fraud by type: {p['fraud_by_type']}.\n\n"
        "Expectations: " + ", ".join(f"{k}={v}" for k, v in expectations.items()) + "\n",
        encoding="utf-8")

    print(json.dumps(expectations, indent=2))
    print("neo4j:", out["neo4j"])
    print("wrote", dest, "and", twin)
    failed = [k for k, v in expectations.items() if v is False]
    if failed:
        print("DEVIATIONS (explain them in docs/decisions/lab_notebook.md):", failed)
        sys.exit(1)
