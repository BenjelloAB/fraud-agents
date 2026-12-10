import pandas as pd
from src.data.interim import optimize_dtypes


def _df():
    return pd.DataFrame({
        "amount": [0.10, 12345678.01],     # money: must stay float64
        "V1": [0.5, 1.5],                  # feature: float32 is fine
        "n": [1, 2],
        "t": ["a", "b"],
        "name": ["C1", "C2"],
    })


def test_money_stays_float64_features_shrink():
    out = optimize_dtypes(_df(), keep_float64=["amount"], keep_string=["name"])
    assert out["amount"].dtype == "float64"
    assert out["V1"].dtype == "float32"
    assert out["n"].dtype.itemsize == 1


def test_text_becomes_category_except_ids():
    out = optimize_dtypes(_df(), keep_float64=["amount"], keep_string=["name"])
    assert out["t"].dtype.name == "category"
    assert out["name"].dtype.name != "category"


def test_values_preserved():
    out = optimize_dtypes(_df(), keep_float64=["amount"], keep_string=["name"])
    assert out["amount"].tolist() == [0.10, 12345678.01]
    assert out["t"].astype(str).tolist() == ["a", "b"]
