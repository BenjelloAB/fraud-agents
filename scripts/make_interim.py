"""raw CSV -> data/interim/*.parquet  (reproducible with `make interim`)."""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_global
from src.data.interim import csv_to_parquet, PAYSIM_FLOAT64, PAYSIM_STRINGS, IEEE_FLOAT64

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="rebuild even if Parquet exists")
    a = ap.parse_args()

    cfg = load_global()
    raw_i, raw_p = ROOT / cfg.paths["raw_ieee"], ROOT / cfg.paths["raw_paysim"]
    out = ROOT / cfg.paths["interim"]

    jobs = [
        (raw_i / "train_transaction.csv", out / "ieee_cis" / "train_transaction.parquet", IEEE_FLOAT64, ()),
        (raw_i / "train_identity.csv",    out / "ieee_cis" / "train_identity.parquet",    (), ()),
        (sorted(raw_p.glob("*.csv"))[0],  out / "paysim" / "paysim.parquet",              PAYSIM_FLOAT64, PAYSIM_STRINGS),
    ]
    manifest = []
    for csv, pq, f64, strs in jobs:
        print("->", csv.name)
        manifest.append(csv_to_parquet(csv, pq, f64, strs, force=a.force))
        print("  ", manifest[-1])

    dest = ROOT / cfg.paths["reports"] / "metrics" / "m0_interim_manifest.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(manifest, indent=2))
    print("wrote", dest)
