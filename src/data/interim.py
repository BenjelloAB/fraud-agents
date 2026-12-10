"""Raw CSV -> typed Parquet. Pure functions, unit-tested on tiny frames (no data needed)."""
from __future__ import annotations
from pathlib import Path
import pandas as pd

# PaySim money columns: keep float64 (float32 would break balance-consistency checks in M2)
PAYSIM_FLOAT64 = ["amount", "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest"]
PAYSIM_STRINGS = ["nameOrig", "nameDest"]          # ~6M distinct values: not categorical
IEEE_FLOAT64 = ["TransactionAmt"]


def optimize_dtypes(df: pd.DataFrame, keep_float64=(), keep_string=()) -> pd.DataFrame:
    """float64 -> float32 (except keep_float64), int64 -> smallest int, text -> category
    (except keep_string, which become pyarrow strings)."""
    for c in df.columns:
        s = df[c]
        if c in keep_float64:
            continue
        if pd.api.types.is_float_dtype(s):
            df[c] = s.astype("float32")
        elif pd.api.types.is_integer_dtype(s):
            df[c] = pd.to_numeric(s, downcast="integer")
        elif pd.api.types.is_bool_dtype(s):
            continue
        elif s.dtype == object or pd.api.types.is_string_dtype(s):
            df[c] = s.astype("string[pyarrow]") if c in keep_string else s.astype("category")
    return df


def csv_to_parquet(csv: Path, out: Path, keep_float64=(), keep_string=(), force: bool = False) -> dict:
    if out.exists() and not force:
        return {"source": csv.name, "output": str(out), "skipped": "exists (use --force)"}
    df = pd.read_csv(csv, low_memory=False)
    rows, cols = len(df), df.shape[1]
    df = optimize_dtypes(df, keep_float64, keep_string)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    return {
        "source": csv.name, "output": str(out), "rows": int(rows), "columns": int(cols),
        "parquet_mb": round(out.stat().st_size / 1e6, 1),
        "memory_mb_after_downcast": round(float(df.memory_usage(deep=True).sum()) / 1e6, 1),
    }
