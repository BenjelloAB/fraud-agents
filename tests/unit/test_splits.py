import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np
import pandas as pd
import pytest
from src.config import SplitCfg
from src.data import splits


def _df(n=5000, n_ts=400, seed=0):
    rng = np.random.default_rng(seed)
    t = np.sort(rng.integers(0, n_ts, n))          # heavy timestamp ties on purpose
    y = (rng.random(n) < 0.05).astype(int)
    y[::50] = 1                                      # guarantee fraud everywhere
    return pd.DataFrame({"id": np.arange(n), "t": t, "y": y})


def test_chronological_and_disjoint():
    df = _df()
    spec = splits.make_split_spec("x", df, "t", "y", SplitCfg(train=.7, val=.15, test=.15), 10, "s")
    lab = splits.assign_split(df.t.to_numpy(), spec["val_start"], spec["test_start"])
    tr, va, te = (df[lab == s] for s in ("train", "val", "test"))
    assert tr.t.max() < va.t.min() and va.t.max() < te.t.min()
    assert not (set(tr.id) & set(va.id)) and not (set(va.id) & set(te.id)) and not (set(tr.id) & set(te.id))
    assert len(tr) + len(va) + len(te) == len(df)
    assert all(spec["fraud_counts"][s] > 0 for s in ("train", "val", "test"))
    assert spec["train_time_range"][1] < spec["val_time_range"][0] < spec["val_time_range"][1] < spec["test_time_range"][0]


def test_ratios_close_despite_ties():
    df = _df()
    spec = splits.make_split_spec("x", df, "t", "y", SplitCfg(train=.7, val=.15, test=.15), 10, "s")
    rc = spec["row_counts"]; n = sum(rc.values())
    assert abs(rc["train"] / n - .70) < .03 and abs(rc["val"] / n - .15) < .03


def test_identical_timestamps_never_straddle():
    df = _df()
    v, t = splits.compute_cutoffs(df.t.to_numpy())
    lab = splits.assign_split(df.t.to_numpy(), v, t)
    assert (pd.Series(lab).groupby(df.t.to_numpy()).nunique() == 1).all()


def test_order_is_shuffle_invariant():
    df = _df().sample(frac=1, random_state=1)
    o = splits.chronological_order(df.t.to_numpy(), df.id.to_numpy())
    s = df.iloc[o]
    assert (np.diff(s.t.to_numpy()) >= 0).all()


def test_degenerate_raises():
    with pytest.raises(ValueError):
        splits.compute_cutoffs(np.zeros(100))


def test_split_cfg_must_sum_to_one():
    with pytest.raises(ValueError):
        SplitCfg(train=.7, val=.2, test=.2)
