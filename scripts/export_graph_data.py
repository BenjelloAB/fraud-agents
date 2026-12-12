
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.graph.snapshots import assign_split, build_registry, get_meta, save_registry

EXP = ROOT / "data" / "graph_exports"
EXP.mkdir(parents=True, exist_ok=True)
PARITY = ROOT / "reports" / "metrics" / "m3_graph_parity.json"
split = lambda n: json.loads((ROOT / "data" / "splits" / n).read_text())


def export_ieee(meta):
    cols = ["TransactionID", "TransactionDT", "TransactionAmt", "isFraud", "addr1", "addr2", "P_emaildomain", "DeviceInfo"]
    df = pd.read_parquet(ROOT / "data/interim/ieee_cis_merged.parquet", columns=cols)
    em = pd.read_parquet(ROOT / "data/processed/ieee_cis/entity_map.parquet", columns=["TransactionID", "entity_id"])
    df = df.merge(em, on="TransactionID", how="left")
    df["split"] = assign_split(df["TransactionDT"].to_numpy(), split("ieee_cis_split.json"))
    df["label_time"] = df["TransactionDT"] + meta["ieee"]["label_delay"]
    a1, a2 = df["addr1"], df["addr2"].fillna(-1)
    df["addr_key"] = np.where(a1.notna(), a1.fillna(-1).astype(int).astype(str) + "_" + a2.astype(int).astype(str), None)
    caps = meta["ieee"]["caps"]
    specs = [("DeviceInfo", "Device", "ieee_devices.csv", "ieee_rel_used.csv", "device_id", "id", "rel_USED"),
             ("P_emaildomain", "EmailDomain", "ieee_emails.csv", "ieee_rel_email.csv", "email", "name", "rel_USES_EMAIL"),
             ("addr_key", "Address", "ieee_addresses.csv", "ieee_rel_addr.csv", "addr", "key", "rel_LOCATED_AT")]
    dropped, before, after, counts = {}, {}, {}, {}
    for col, label, node_f, rel_f, rel_col, node_col, rel_name in specs:
        pr = df[["entity_id", "TransactionDT", col]].dropna(subset=[col]).astype({col: str})
        pr = pr.groupby(["entity_id", col], as_index=False)["TransactionDT"].min().rename(columns={"TransactionDT": "first_seen"})
        deg = pr.groupby(col).size()
        bad = deg[deg > caps[label]].index
        dropped[label] = {"cap": caps[label], "n_dropped": int(len(bad)),
                          "top_dropped": {str(k): int(v) for k, v in deg[bad].nlargest(10).items()}}
        keep = pr[~pr[col].isin(bad)]
        before[label], after[label] = deg.to_numpy(), keep.groupby(col).size().to_numpy()
        keep.rename(columns={"entity_id": "uid", col: rel_col})[["uid", rel_col, "first_seen"]].to_csv(EXP / rel_f, index=False)
        pd.DataFrame({node_col: keep[col].unique()}).to_csv(EXP / node_f, index=False)
        counts[label], counts[rel_name] = int(keep[col].nunique()), int(len(keep))
    ents = df["entity_id"].dropna().unique()
    pd.DataFrame({"uid": ents}).to_csv(EXP / "ieee_entities.csv", index=False)
    df[["entity_id", "TransactionID"]].rename(columns={"entity_id": "uid", "TransactionID": "tx_id"}).to_csv(EXP / "ieee_rel_made.csv", index=False)
    (df.rename(columns={"TransactionID": "id", "TransactionAmt": "amount", "TransactionDT": "event_time", "isFraud": "is_fraud"})
       [["id", "amount", "event_time", "label_time", "is_fraud", "split"]].to_csv(EXP / "ieee_transactions.csv", index=False))
    counts.update({"Entity": int(len(ents)), "Transaction": int(len(df)), "fraud_tx": int(df["isFraud"].sum()), "rel_MADE": int(len(df))})
    fig, ax = plt.subplots(2, 3, figsize=(13, 6))
    for j, lab in enumerate(before):
        for i, (d, t) in enumerate(((before, "avant cap"), (after, "apres cap"))):
            ax[i, j].hist(d[lab], bins=50, log=True)
            ax[i, j].set_title(f"{lab} - {t}")
    fig.tight_layout()
    (ROOT / "reports/figures").mkdir(parents=True, exist_ok=True)
    fig.savefig(ROOT / "reports/figures/m3_degree_distributions.png", dpi=120)
    plt.close(fig)
    return (int(df["TransactionDT"].min()), int(df["TransactionDT"].max())), dropped, counts


def export_paysim(meta):
    df = pd.read_parquet(ROOT / "data/interim/paysim/paysim.parquet")
    if "tx_id" not in df.columns:
        df["tx_id"] = np.arange(len(df))
    trange = (int(df["step"].min()), int(df["step"].max()))
    df = df[df["type"].isin(["TRANSFER", "CASH_OUT"])].copy()
    df["split"] = assign_split(df["step"].to_numpy(), split("paysim_split.json"))
    df["label_time"] = df["step"] + meta["paysim"]["label_delay"]
    ids = pd.Series(pd.concat([df["nameOrig"].astype(str), df["nameDest"].astype(str)]).unique())
    pd.DataFrame({"id": ids, "is_merchant": ids.str.startswith("M")}).to_csv(EXP / "paysim_accounts.csv", index=False)
    counts = {"Account": int(len(ids))}
    for typ, f in (("TRANSFER", "paysim_transfers.csv"), ("CASH_OUT", "paysim_cashouts.csv")):
        s = df[df["type"] == typ]
        (s.rename(columns={"nameOrig": "src", "nameDest": "dst", "isFraud": "is_fraud"})
          [["tx_id", "src", "dst", "step", "amount", "label_time", "is_fraud", "split"]].to_csv(EXP / f, index=False))
        counts[f"rel_{typ}"], counts[f"fraud_{typ}"] = int(len(s)), int(s["isFraud"].sum())
    return trange, counts


def main():
    meta = get_meta()
    t_ieee, dropped, c_ieee = export_ieee(meta)
    t_pay, c_pay = export_paysim(meta)
    reg = build_registry({"ieee": t_ieee, "paysim": t_pay})
    save_registry(reg)
    PARITY.parent.mkdir(parents=True, exist_ok=True)
    PARITY.write_text(json.dumps({"export": {"dropped_supernodes": dropped},
                                  "expected": {"ieee": c_ieee, "paysim": c_pay}}, indent=2), encoding="utf-8")
    for ds in reg:
        print(ds, [(s["snapshot_id"], s["cutoff_time"]) for s in reg[ds]["snapshots"][:3]], "...", len(reg[ds]["snapshots"]), "snapshots")
    print("CSV dans", EXP)


if __name__ == "__main__":
    main()
