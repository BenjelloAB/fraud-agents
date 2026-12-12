
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "data" / "processed" / "snapshot_registry.json"


def _yaml(name: str) -> dict:
    return yaml.safe_load((ROOT / "configs" / name).read_text(encoding="utf-8"))


def get_meta() -> dict:
    g, gr = _yaml("global.yaml"), _yaml("graph.yaml")
    return {"ieee": {"cadence": int(gr["ieee_cis"]["snapshot_cadence_seconds"]),
                     "label_delay": int(g["label_delay"]["ieee_cis_seconds"]),
                     "caps": gr["ieee_cis"]["supernode_max_degree"]},
            "paysim": {"cadence": int(gr["paysim"]["snapshot_cadence_steps"]),
                       "label_delay": int(g["label_delay"]["paysim_steps"])}}


def _hi(r):
    if isinstance(r, dict):
        for k in ("max", "end", "to", "hi"):
            if k in r:
                return r[k]
        return list(r.values())[-1]
    return r[-1]


def assign_split(times: np.ndarray, split: dict) -> np.ndarray:
    tr, va = _hi(split["train_time_range"]), _hi(split["val_time_range"])
    return np.where(times <= tr, "train", np.where(times <= va, "val", "test"))


def build_registry(t_range: dict) -> dict:
    meta, reg = get_meta(), {}
    for ds, (tmin, tmax) in t_range.items():
        cad = meta[ds]["cadence"]
        start = (int(tmin) // cad) * cad
        n = (int(tmax) - start) // cad + 1
        snaps = [{"snapshot_id": f"{ds}_S{k:03d}", "cutoff_time": start + k * cad,
                  "valid_from": start + k * cad, "valid_to": start + (k + 1) * cad} for k in range(n)]
        reg[ds] = {"cadence": cad, "label_delay": meta[ds]["label_delay"], "start": start,
                   "t_min": int(tmin), "t_max": int(tmax), "snapshots": snaps}
    return reg


def get_snapshot_for_time(dataset: str, event_time: int, registry: dict) -> dict:
    r = registry[dataset]
    if event_time < r["start"]:
        raise ValueError("event_time before first snapshot")
    k = min((int(event_time) - r["start"]) // r["cadence"], len(r["snapshots"]) - 1)
    return dict(r["snapshots"][k])


def visible_edge_mask(event_times, cutoff: int):
    return np.asarray(event_times) < cutoff


def visible_label_mask(label_times, cutoff: int):
    return np.asarray(label_times) <= cutoff


def save_registry(reg: dict, path: Path = REGISTRY_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reg, indent=2), encoding="utf-8")


def load_registry(path: Path = REGISTRY_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
