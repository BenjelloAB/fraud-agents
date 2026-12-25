"""A4 loader: reuse M8's three-system drift protocol (evaluate_drift_systems) or its saved preview JSON."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_or_run_drift(run: bool = False) -> dict:
    """Preference: saved reports/metrics/m8_drift_preview.json; else run scripts/run_drift_timeline.py's
    evaluate_drift_systems if importable and `run=True`. SYNTHETIC data only."""
    p = ROOT / "reports/metrics/m8_drift_preview.json"
    if p.exists() and not run:
        return json.loads(p.read_text())
    f = ROOT / "scripts/run_drift_timeline.py"
    if not f.exists():
        return {ds: {"status": "skipped", "reason": "scripts/run_drift_timeline.py missing"} for ds in ("paysim", "ieee")}
    out = {}
    try:
        spec = importlib.util.spec_from_file_location("run_drift_timeline", f)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    except Exception as e:  # noqa: BLE001
        return {ds: {"status": "error", "error": f"{type(e).__name__}: {e}"[:200]} for ds in ("paysim", "ieee")}
    for ds in ("paysim", "ieee"):
        try:
            out[ds] = mod.evaluate_drift_systems(ds)
        except Exception as e:  # noqa: BLE001
            out[ds] = {"status": "error", "error": f"{type(e).__name__}: {e}"[:200]}
    return out
