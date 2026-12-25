"""Segment fairness on NON-PROTECTED operational segments (ProductCD, DeviceType, amount bucket)."""
from __future__ import annotations

import numpy as np


def amount_bucket(amounts, n=4) -> list[str]:
    a = np.asarray(amounts, float)
    edges = np.quantile(a, np.linspace(0, 1, n + 1)[1:-1])
    return [f"Q{int(np.searchsorted(edges, x, side='right')) + 1}" for x in a]


def segment_report(records: list[dict], keys=("ProductCD", "DeviceType", "amount_bucket"), min_n=20) -> dict:
    rs = [r for r in records if r.get("status") != "error"]
    if not rs:
        return {}
    for r, b in zip(rs, amount_bucket([r["amount"] for r in rs])):
        r.setdefault("seg", {}).setdefault("amount_bucket", b)
    w = np.array([float(r.get("w", 1.0)) for r in rs])
    alert = np.array([r["action"] != "APPROVE" for r in rs]); leg = np.array([int(r["y"]) == 0 for r in rs])
    overall = {"alert_rate": float((w * alert).sum() / w.sum()), "fpr_legit": float((w[leg] * alert[leg]).sum() / w[leg].sum()) if leg.any() else None}
    out = {"overall": overall, "segments": {}, "note": "non-protected operational segments; no demographic attributes exist in either dataset"}
    for k in keys:
        vals = sorted({str(r["seg"].get(k)) for r in rs if r.get("seg", {}).get(k) is not None})
        rows = {}
        for v in vals:
            m = np.array([str(r.get("seg", {}).get(k)) == v for r in rs])
            ml = m & leg
            if m.sum() < min_n:
                rows[v] = {"n": int(m.sum()), "status": f"skipped: n<{min_n}"}; continue
            ar = float((w[m] * alert[m]).sum() / w[m].sum())
            fp = float((w[ml] * alert[ml]).sum() / w[ml].sum()) if ml.any() else None
            rows[v] = {"n": int(m.sum()), "alert_rate": ar, "fpr_legit": fp,
                       "fpr_ratio_vs_overall": (fp / overall["fpr_legit"]) if fp is not None and overall["fpr_legit"] else None}
        ratios = [x["fpr_ratio_vs_overall"] for x in rows.values() if x.get("fpr_ratio_vs_overall") is not None]
        out["segments"][k] = {"values": rows, "max_fpr_ratio": max(ratios) if ratios else None,
                              "min_fpr_ratio": min(ratios) if ratios else None}
    return out
