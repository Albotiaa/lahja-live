"""Record TikTok LIVE audio from creators who gave permission.

Only handles listed in data/consent/creators.jsonl are ever recorded. One line
per creator:

    {"handle": "example_user", "dialect": "gulf", "consent": "2026-11-12", "via": "WhatsApp", "notes": ""}

data/ is git-ignored, so handles and recordings never enter the repository.
Recordings are used for private evaluation only and are not redistributed
(report Section 1.2.3).

The recorder is Michele0303/tiktok-live-recorder (MIT), pinned to a commit
and installed in its own virtualenv under data/tools/, because yt-dlp cannot
record TikTok LIVE (docs/ISSUES.md I-01).

    python -m tools.record_live setup        # clone + install the recorder once
    python -m tools.record_live run          # poll the consented handles, record when live
    python -m tools.record_live ingest       # convert new recordings to 16 kHz mono WAV
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from lahja.config import ROOT

REPO = "https://github.com/Michele0303/tiktok-live-recorder.git"
PIN = "main"   # replaced by the resolved commit on setup and recorded in data/tools/recorder.json
TOOLS = ROOT / "data" / "tools"
SRC = TOOLS / "tiktok-live-recorder"
VENV = TOOLS / "recorder-venv"
CONSENT = ROOT / "data" / "consent" / "creators.jsonl"
RAW = ROOT / "data" / "recordings" / "raw"
WAV = ROOT / "data" / "recordings" / "wav"
HANDLE = re.compile(r"^[A-Za-z0-9._]{2,24}$")


def consented() -> list[dict]:
    if not CONSENT.exists():
        sys.exit(f"No consent file at {CONSENT.relative_to(ROOT)}; nothing will be recorded.")
    rows = []
    for line in CONSENT.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if not HANDLE.match(r.get("handle", "")) or not r.get("consent"):
            sys.exit(f"Bad consent entry (needs a valid handle and a consent date): {line}")
        rows.append(r)
    return rows


def setup() -> None:
    TOOLS.mkdir(parents=True, exist_ok=True)
    if not SRC.exists():
        subprocess.run(["git", "clone", "--depth", "50", REPO, str(SRC)], check=True)
    commit = subprocess.run(["git", "-C", str(SRC), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    if not VENV.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    req = next((p for p in [SRC / "requirements.txt", SRC / "src" / "requirements.txt"] if p.exists()), None)
    if req:
        subprocess.run([str(VENV / "bin" / "pip"), "install", "-q", "-r", str(req)], check=True)
    elif (SRC / "pyproject.toml").exists():   # newer versions ship a pyproject only
        subprocess.run([str(VENV / "bin" / "pip"), "install", "-q", str(SRC)], check=True)
    (TOOLS / "recorder.json").write_text(json.dumps({"repo": REPO, "commit": commit, "set_up": time.strftime("%Y-%m-%d")}, indent=1))
    print(f"recorder ready at {SRC.relative_to(ROOT)} @ {commit[:12]}")


def run(interval_min: int) -> None:
    handles = [r["handle"] for r in consented()]
    main_py = next((p for p in [SRC / "src" / "main.py", SRC / "main.py"] if p.exists()), None)
    if main_py is None:
        sys.exit("Recorder not set up; run `python -m tools.record_live setup` first.")
    RAW.mkdir(parents=True, exist_ok=True)
    cmd = [str(VENV / "bin" / "python"), str(main_py), "-user", ",".join(handles), "-mode", "automatic",
           "-automatic_interval", str(interval_min), "-output", str(RAW), "-no-update-check"]
    print(f"watching {len(handles)} consented creator(s); recordings -> {RAW.relative_to(ROOT)}")
    subprocess.run(cmd, cwd=main_py.parent, check=False)


def ingest() -> None:
    """Convert recordings to 16 kHz mono WAV and list them for transcription."""
    creators = {r["handle"].lower(): r for r in consented()}
    WAV.mkdir(parents=True, exist_ok=True)
    out = ROOT / "data" / "manifests" / "own_recordings_raw.jsonl"
    seen = set()
    if out.exists():
        seen = {json.loads(l)["source_file"] for l in out.read_text(encoding="utf-8").splitlines() if l.strip()}
    added = 0
    with open(out, "a", encoding="utf-8") as f:
        for src in sorted(RAW.rglob("*")):
            if src.suffix.lower() not in {".mp4", ".flv", ".ts", ".m4a"} or src.name in seen:
                continue
            handle = next((h for h in creators if h in src.name.lower()), None)
            if handle is None:
                print(f"skip {src.name}: not from a consented creator")
                continue
            # Pseudonymous id: creator index in the consent file, never the handle.
            cid = f"c{list(creators).index(handle):02d}"
            dst = WAV / f"{cid}-{src.stem[-15:]}.wav"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
                            "-sample_fmt", "s16", str(dst)], check=True)
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(dst)],
                                       capture_output=True, text=True, check=True).stdout.strip())
            f.write(json.dumps({"creator": cid, "dialect": creators[handle].get("dialect"), "source_file": src.name,
                                "audio": str(dst.relative_to(ROOT)), "duration": round(dur, 1)}) + "\n")
            added += 1
    print(f"ingested {added} new recording(s) -> {out.relative_to(ROOT)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["setup", "run", "ingest"])
    ap.add_argument("--interval", type=int, default=5, help="minutes between live checks")
    a = ap.parse_args()
    {"setup": setup, "run": lambda: run(a.interval), "ingest": ingest}[a.cmd]()


if __name__ == "__main__":
    main()
