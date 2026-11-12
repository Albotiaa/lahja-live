"""Configuration loading: default YAML, optional experiment overrides, then
command-line `section.key=value` overrides."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT = ROOT / "configs" / "default.yaml"


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(*overrides: str | Path, sets: list[str] | None = None) -> dict[str, Any]:
    with open(DEFAULT, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    for path in overrides:
        with open(path, encoding="utf-8") as f:
            cfg = _merge(cfg, yaml.safe_load(f) or {})
    for item in sets or []:
        key, _, raw = item.partition("=")
        node = cfg
        *parents, leaf = key.split(".")
        for p in parents:
            if not isinstance(node.get(p), dict):
                raise KeyError(f"unknown config section in override: {key}")
            node = node[p]
        if leaf not in node:
            raise KeyError(f"unknown config key in override: {key} (typo? add it to configs/default.yaml)")
        node[leaf] = yaml.safe_load(raw)
    return cfg


def resolve_path(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p
