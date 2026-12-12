
import numpy as np, pandas as pd
from src.graph.loaders import Recorder, run_plan, IEEE_PLAN
from src.graph.snapshots import build_registry, get_snapshot_for_time, visible_edge_mask, visible_label_mask

RANGES = {"ieee": (86400, 15811200), "paysim": (1, 743)}
REG = build_registry(RANGES)


def test_cutoff_le_event_time():
    for ds, (lo, hi) in RANGES.items():
        for t in np.linspace(lo, hi, 500).astype(int):
            s = get_snapshot_for_time(ds, int(t), REG)
            assert s["cutoff_time"] <= t < s["valid_to"]


def test_future_label_excluded():
    cutoff = 900
    assert visible_label_mask([850, 900, 950], cutoff).tolist() == [True, True, False]
    assert visible_edge_mask([899, 900, 1000], cutoff).tolist() == [True, False, False]


def test_loader_batches(tmp_path):
    pd.DataFrame({"uid": [f"u{i}" for i in range(12001)]}).to_csv(tmp_path / "ieee_entities.csv", index=False)
    rec = Recorder()
    run_plan(rec, IEEE_PLAN[:1], tmp_path)
    assert [len(p["rows"]) for _, p in rec.calls] == [5000, 5000, 2001]
    assert "UNWIND $rows" in rec.calls[0][0] and "MERGE" in rec.calls[0][0]
