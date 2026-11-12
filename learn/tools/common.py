"""Shared helpers for the learning app's data builders.

The builders only *read* the project's results and data and write small JSON
files into learn/data/. They never decode audio with a model, start the
server or run an evaluation.

Results and session audio live in the main checkout, which may not be the
checkout these scripts sit in (a git worktree has no results/runs/). Pass
--root or set LAHJA_ROOT to point at it.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEARN = HERE.parent
REPO = LEARN.parent          # the checkout that contains learn/ (and lahja/)
DATA_OUT = LEARN / "data"

# Runs the app shows. Each id is a directory under results/runs/.
RUNS = {
    "offline_dialect": "20261112-124021-offline-dialect-bbfcd911",
    "offline_stock": "20261112-130143-offline-stock-40f0bbe7",
    "offline_dialect_dev": "20261112-134424-offline-dialect-dev-a7b6fa80",
    "stream_h0": "20261112-134919-stream-dev-h0-a7b6fa80",
    "stream_h03": "20261112-142610-stream-dev-h03-e0a1efc4",
    "stream_h06": "20261112-145138-stream-dev-h06-f7cd9cee",
    "stream_stable": "20261112-162001-stream-dev-stable-dc40c598",   # still running when the app was built
    "phantom_tune": "20261112-151706-phantom-tune-946e9d00",
}


def parse_root(description: str) -> tuple[argparse.Namespace, Path]:
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--root", type=Path, default=Path(os.environ.get("LAHJA_ROOT", REPO)),
                    help="checkout that holds results/ and data/ (default: LAHJA_ROOT or this checkout)")
    a = ap.parse_args()
    root = a.root.resolve()
    if not (root / "results" / "runs").is_dir():
        raise SystemExit(f"{root}/results/runs not found; pass --root <main checkout>")
    return a, root


def load_normaliser():
    """The project's own scoring normaliser (stdlib only), loaded by path so the
    app uses exactly the rules the evaluation uses."""
    path = REPO / "lahja" / "delivery" / "normalise.py"
    spec = importlib.util.spec_from_file_location("lahja_normalise", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_json(name: str, obj) -> Path:
    DATA_OUT.mkdir(parents=True, exist_ok=True)
    out = DATA_OUT / name
    out.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {out.relative_to(REPO)} ({out.stat().st_size / 1024:.1f} KB)")
    return out


def r(x, nd=4):
    return None if x is None else round(float(x), nd)
