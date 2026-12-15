"""Sandbox harness. Reads Python code from stdin, runs it with `df` preloaded.

Usage: python harness.py /data/extract.parquet   (code on stdin)
Defence in depth: the host already ran an AST policy check; this restricts
builtins and imports again inside the container.
"""
import builtins
import math
import statistics
import sys

import numpy as np
import pandas as pd

ALLOWED = {"pandas", "numpy", "math", "statistics"}
SAFE_NAMES = [
    "abs", "all", "any", "bool", "dict", "enumerate", "filter", "float", "int",
    "isinstance", "len", "list", "map", "max", "min", "print", "range", "reversed",
    "round", "set", "sorted", "str", "sum", "tuple", "zip", "True", "False", "None",
    "Exception", "ValueError", "KeyError", "TypeError",
]


def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if name.split(".")[0] not in ALLOWED:
        raise ImportError(f"import of '{name}' is blocked in sandbox")
    return builtins.__import__(name, globals, locals, fromlist, level)


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "/data/extract.parquet"
    code = sys.stdin.read()
    df = pd.read_parquet(path)
    safe = {n: getattr(builtins, n) for n in SAFE_NAMES}
    safe["__import__"] = _safe_import
    env = {"__builtins__": safe, "pd": pd, "np": np, "math": math,
           "statistics": statistics, "df": df}
    exec(compile(code, "<execute_python>", "exec"), env)  # noqa: S102
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as exc:  # report, never leak a host traceback path
        print(f"SANDBOX_ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
