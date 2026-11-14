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
    python -m tools.record_live watch        # poll the consented handles, record when live (streamlink)
    python -m tools.record_live run          # same with tiktok-live-recorder (fallback)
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
    _ipv4_patch()
    (TOOLS / "recorder.json").write_text(json.dumps({"repo": REPO, "commit": commit, "set_up": time.strftime("%Y-%m-%d")}, indent=1))
    print(f"recorder ready at {SRC.relative_to(ROOT)} @ {commit[:12]}")


IPV4_PATCH = """# Written by tools/record_live.py (docs/ISSUES.md I-18).
# curl_cffi tries IPv6 first; on this network IPv6 connections hang, so the
# recorder's HTTPS calls timed out. Force IPv4 for every curl_cffi session.
try:
    from curl_cffi import CurlOpt
    import curl_cffi.requests as _r

    def _wrap(cls):
        orig = cls.__init__

        def __init__(self, *a, **kw):
            opts = dict(kw.pop("curl_options", None) or {})
            opts.setdefault(CurlOpt.IPRESOLVE, 1)   # CURL_IPRESOLVE_V4
            orig(self, *a, curl_options=opts, **kw)

        cls.__init__ = __init__

    _wrap(_r.Session)
    if hasattr(_r, "AsyncSession"):
        _wrap(_r.AsyncSession)
except Exception:
    pass
"""


def _ipv4_patch() -> None:
    site = next((VENV / "lib").glob("python3*/site-packages"))
    (site / "sitecustomize.py").write_text(IPV4_PATCH)


def run(interval_min: int, duration_s: int) -> None:
    handles = [r["handle"] for r in consented()]
    main_py = next((p for p in [SRC / "src" / "main.py", SRC / "main.py"] if p.exists()), None)
    if main_py is None:
        sys.exit("Recorder not set up; run `python -m tools.record_live setup` first.")
    RAW.mkdir(parents=True, exist_ok=True)
    cmd = [str(VENV / "bin" / "python"), str(main_py), "-user", ",".join(handles), "-mode", "automatic",
           "-automatic_interval", str(interval_min), "-output", str(RAW), "-no-update-check"]
    if duration_s:
        cmd += ["-duration", str(duration_s)]   # cap each recording (enough speech, bounded disk use)
    print(f"watching {len(handles)} consented creator(s); recordings -> {RAW.relative_to(ROOT)}")
    subprocess.run(cmd, cwd=main_py.parent, check=False)


STREAMLINK = VENV / "bin" / "streamlink"


def _is_live(handle: str) -> bool:
    url = f"https://www.tiktok.com/@{handle}/live"
    r = subprocess.run([str(STREAMLINK), "--http-timeout", "20", "--json", url], capture_output=True, text=True, timeout=90)
    try:
        return "streams" in json.loads(r.stdout or "{}")
    except ValueError:
        return False


def watch(interval_min: int, duration_s: int) -> None:
    """Primary recorder (docs/ISSUES.md I-18): streamlink's TikTok plugin, which
    talks to TikTok directly. tiktok-live-recorder depends on third-party
    signing services that refuse connections from this machine.

    Every `interval_min` minutes each consented creator not already being
    recorded is checked; a live one is recorded (lowest quality: only the audio
    is used) until the stream ends or `duration_s` passes. A creator whose
    recording hit the cap is skipped until they have been seen offline once,
    so one live session gives at most `duration_s` of audio."""
    if not STREAMLINK.exists():
        sys.exit("streamlink missing: data/tools/recorder-venv/bin/pip install streamlink")
    RAW.mkdir(parents=True, exist_ok=True)
    active: dict[str, tuple[subprocess.Popen, float, Path]] = {}
    last_size: dict[str, int] = {}   # file size at the previous check, to detect stalls
    cap_file = RAW.parent / "capped.json"   # survives restarts of the watcher
    capped: set[str] = set(json.loads(cap_file.read_text())) if cap_file.exists() else set()
    save_capped = lambda: cap_file.write_text(json.dumps(sorted(capped)))
    log = lambda m: print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {m}", flush=True)
    log(f"watching {len(consented())} consented creator(s) every {interval_min} min; cap {duration_s} s per recording")
    while True:
        handles = [r["handle"] for r in consented()]   # re-read: creators can be added or removed
        for h, (proc, t0, out) in list(active.items()):
            # A stream that stopped growing since the last check has stalled (seen after
            # the Mac slept mid-recording, I-22): stop it without capping, so a creator
            # still live is picked up again on the next check.
            size_now = out.stat().st_size if out.exists() else 0
            stalled = proc.poll() is None and time.time() - t0 > 60 and size_now <= last_size.get(h, -1)
            last_size[h] = size_now
            if stalled:
                log(f"@{h}: no new data since the last check (stalled)")
            if proc.poll() is not None or stalled or time.time() - t0 > duration_s or h not in handles:
                if proc.poll() is None:
                    if time.time() - t0 > duration_s and not stalled:
                        capped.add(h)
                        save_capped()
                    proc.terminate()
                    try:
                        proc.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                size = out.stat().st_size / 1e6 if out.exists() else 0
                log(f"stopped @{h} after {int(time.time() - t0)} s, {size:.1f} MB -> {out.name}")
                del active[h]
                last_size.pop(h, None)
        for h in handles:
            if h in active:
                continue
            try:
                live = _is_live(h)
            except subprocess.TimeoutExpired:
                log(f"@{h}: live check timed out")
                continue
            if not live and h in capped:
                capped.discard(h)
                save_capped()
            elif h in capped:
                continue
            if live:
                out = RAW / f"{h}-{time.strftime('%Y%m%d-%H%M%S')}.ts"
                proc = subprocess.Popen([str(STREAMLINK), "--http-timeout", "20", "-o", str(out),
                                         f"https://www.tiktok.com/@{h}/live", "audio_only,worst"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                active[h] = (proc, time.time(), out)
                log(f"@{h} is live: recording -> {out.name}")
        log(f"checked {len(handles)}; recording now: {', '.join('@' + h for h in active) or 'none'}")
        time.sleep(interval_min * 60)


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
    ap.add_argument("cmd", choices=["setup", "watch", "run", "ingest"],
                    help="watch: streamlink recorder (primary); run: tiktok-live-recorder (fallback)")
    ap.add_argument("--interval", type=int, default=5, help="minutes between live checks")
    ap.add_argument("--duration", type=int, default=2700, help="maximum seconds per recording (0 = no cap)")
    a = ap.parse_args()
    {"setup": setup, "watch": lambda: watch(a.interval, a.duration), "run": lambda: run(a.interval, a.duration),
     "ingest": ingest}[a.cmd]()


if __name__ == "__main__":
    main()
