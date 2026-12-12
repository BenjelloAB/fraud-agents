import numpy as np, pandas as pd
from src.features.behavioral import compute_behavioral_features, zscore, MIN_HIST_Z


def toy():
    rows = [dict(TransactionID=k, entity_id="A", TransactionDT=k * 10, TransactionAmt=10.0 + k,
                 DeviceInfo="d1" if k % 3 else "d2", P_emaildomain="x.com", addr1=300.0) for k in range(1, 21)]
    rows += [dict(TransactionID=100, entity_id="A", TransactionDT=100, TransactionAmt=55.0, DeviceInfo="d1", P_emaildomain="x.com", addr1=300.0),
             dict(TransactionID=101, entity_id="A", TransactionDT=100, TransactionAmt=77.0, DeviceInfo="d9", P_emaildomain="y.com", addr1=301.0)]
    rows += [dict(TransactionID=200 + k, entity_id="B", TransactionDT=k * 15, TransactionAmt=5.0 * k, DeviceInfo="b1", P_emaildomain="z.com", addr1=1.0) for k in range(1, 12)]
    return pd.DataFrame(rows).reset_index(drop=True)


def test_modified_row_does_not_change_past():
    df = toy(); f0 = compute_behavioral_features(df, "ieee")
    df2 = df.copy(); df2.loc[df2.TransactionID == 101, ["TransactionAmt", "DeviceInfo"]] = [9999.0, "zzz"]
    f1 = compute_behavioral_features(df2, "ieee")
    past = (df.TransactionDT <= 100) & (df.TransactionID != 101)
    pd.testing.assert_frame_equal(f0[past], f1[past], check_exact=True)
    r = df.TransactionID == 101
    for c in ("velocity_1h", "velocity_24h", "velocity_7d", "prior_count", "time_since_last_tx"):
        assert f0.loc[r, c].equals(f1.loc[r, c]), c
    fut = (df.TransactionDT > 100) & (df.entity_id == "A")
    assert not f0.loc[fut, "amount_zscore"].equals(f1.loc[fut, "amount_zscore"])


def test_future_shuffle_invariance():
    df = toy(); f0 = compute_behavioral_features(df, "ieee"); t0 = 90
    df2 = df.copy(); m = df2.TransactionDT > t0; rng = np.random.default_rng(1)
    for c in ("TransactionAmt", "DeviceInfo", "P_emaildomain"):
        df2.loc[m, c] = rng.permutation(df2.loc[m, c].to_numpy())
    f1 = compute_behavioral_features(df2, "ieee")
    pd.testing.assert_frame_equal(f0[df.TransactionDT <= t0], f1[df.TransactionDT <= t0], check_exact=True)


def test_first_tx_no_history():
    f = compute_behavioral_features(toy(), "ieee")
    r = f[(toy().TransactionID == 1)].iloc[0]
    assert not r.has_history and r.velocity_24h == 0 and np.isnan(r.amount_zscore) and np.isnan(r.amount_ratio_to_max)
    assert np.isnan(r.time_since_last_tx) and r.new_device and r.new_email and r.new_address


def naive(df):
    out = []
    for _, r in df.iterrows():
        p = df[(df.entity_id == r.entity_id) & (df.TransactionDT < r.TransactionDT)]
        v = lambda w: int((p.TransactionDT > r.TransactionDT - w).sum())
        n = len(p)
        z = np.nan
        if n >= MIN_HIST_Z:
            z = float(zscore(r.TransactionAmt, p.TransactionAmt.mean(), p.TransactionAmt.std(ddof=1)))
        out.append(dict(v1=v(3600), v24=v(86400), v7=v(604800), n=n, z=z,
                        ratio=r.TransactionAmt / p.TransactionAmt.max() if n >= 1 and p.TransactionAmt.max() > 0 else np.nan,
                        tsl=r.TransactionDT - p.TransactionDT.max() if n else np.nan,
                        nd=bool(r.DeviceInfo not in set(p.DeviceInfo)), na=bool(r.addr1 not in set(p.addr1))))
    return pd.DataFrame(out)


def test_vectorized_matches_naive():
    rng = np.random.default_rng(0); N = 200
    df = pd.DataFrame(dict(TransactionID=np.arange(N), entity_id=rng.choice(list("ABCDEFGH"), N),
                           TransactionDT=rng.integers(0, 1500, N) * 1000, TransactionAmt=rng.uniform(1, 500, N),
                           DeviceInfo=rng.choice(["d1", "d2", "d3", "d4"], N), P_emaildomain=rng.choice(["a", "b", "c"], N),
                           addr1=rng.choice([1.0, 2.0, 3.0], N)))
    f, nv = compute_behavioral_features(df, "ieee"), naive(df)
    for a, b in (("velocity_1h", "v1"), ("velocity_24h", "v24"), ("velocity_7d", "v7"), ("prior_count", "n")):
        assert (f[a].to_numpy() == nv[b].to_numpy()).all(), a
    for a, b in (("amount_zscore", "z"), ("amount_ratio_to_max", "ratio"), ("time_since_last_tx", "tsl")):
        np.testing.assert_allclose(f[a].to_numpy(), nv[b].to_numpy(), rtol=1e-6, atol=1e-6, equal_nan=True, err_msg=a)
    assert (f.new_device.to_numpy() == nv.nd.to_numpy()).all() and (f.new_address.to_numpy() == nv.na.to_numpy()).all()