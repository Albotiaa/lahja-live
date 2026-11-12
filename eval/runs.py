"""Run directories: every evaluation run writes its resolved config, the git
commit, the machine, and its outputs under results/runs/<run_id>/, so each
table in the report can be traced to the run that produced it (template
Section 12.4)."""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import time
from pathlib import Path

import yaml

from lahja.config import ROOT


def git_state() -> dict:
    def run(*args):
        try:
            return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        except (subprocess.CalledProcessError, FileNotFoundError):
            return ""
    return {"commit": run("rev-parse", "HEAD"), "dirty": bool(run("status", "--porcelain", "--", "lahja", "eval", "configs"))}


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else "missing"


def hashes(sets: list[str] | None = None) -> dict:
    """Hashes that tie a result to the exact scoring code, config and data."""
    out = {"for_scoring": file_hash(ROOT / "lahja" / "delivery" / "normalise.py"),
           "metrics": file_hash(ROOT / "eval" / "metrics.py"),
           "default_config": file_hash(ROOT / "configs" / "default.yaml")}
    for s in sets or []:
        out[f"manifest:{s}"] = file_hash(ROOT / "data" / "manifests" / f"{s}.jsonl")
        out[f"align:{s}"] = file_hash(ROOT / "data" / "manifests" / f"{s}.align.jsonl")
    return out


def require_clean(allow_dirty: bool) -> None:
    """Reported runs must come from committed code (protocol rule R3)."""
    if git_state()["dirty"] and not allow_dirty:
        raise SystemExit("working tree has uncommitted changes in lahja/, eval/ or configs/; commit first "
                         "(or pass --allow-dirty for a run that will not be reported)")


def new_run(name: str, cfg: dict, extra: dict | None = None) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    digest = hashlib.sha1(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()[:8]
    run_dir = ROOT / "results" / "runs" / f"{stamp}-{name}-{digest}"
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "config.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    meta = {
        "run_id": run_dir.name, "name": name, "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "config_sha1": digest, "git": git_state(), "hashes": hashes((extra or {}).get("sets")),
        "machine": {"platform": platform.platform(), "processor": platform.processor(), "python": platform.python_version()},
        **(extra or {}),
    }
    (run_dir / "run.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    return run_dir


def finish(run_dir: Path, metrics: dict) -> None:
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    meta = json.loads((run_dir / "run.json").read_text())
    meta["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    (run_dir / "run.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
