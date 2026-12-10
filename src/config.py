"""Config loader: reads configs/*.yaml, supports env overrides (FA__section__key=value),
validates with pydantic. Nothing numeric is hard-coded elsewhere."""
from __future__ import annotations
import os
from pathlib import Path
import yaml
from pydantic import BaseModel, model_validator

ROOT = Path(__file__).resolve().parents[1]


class SplitCfg(BaseModel):
    train: float
    val: float
    test: float

    @model_validator(mode="after")
    def _sum_to_one(self):
        if abs(self.train + self.val + self.test - 1.0) > 1e-9:
            raise ValueError("split ratios must sum to 1")
        return self


class LabelDelayCfg(BaseModel):
    ieee_cis_seconds: int
    paysim_steps: int
    sensitivity_ieee_seconds: list[int] = []
    sensitivity_paysim_steps: list[int] = []


class GlobalCfg(BaseModel):
    seed: int
    paths: dict[str, str]
    split: SplitCfg
    label_delay: LabelDelayCfg
    snapshot_cadence: dict | int | None = None


def load_env(path: str | Path | None = None) -> None:
    """Minimal .env reader (KEY=VALUE lines). Existing environment variables win."""
    p = Path(path) if path else ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _apply_env(d: dict) -> dict:
    for k, v in os.environ.items():
        if not k.startswith("FA__"):
            continue
        keys = k[4:].lower().split("__")
        cur = d
        for p in keys[:-1]:
            cur = cur.setdefault(p, {})
        cur[keys[-1]] = yaml.safe_load(v)
    return d


def load_yaml(name: str) -> dict:
    with (ROOT / "configs" / f"{name}.yaml").open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_global() -> GlobalCfg:
    return GlobalCfg(**_apply_env(load_yaml("global")))
