"""Build the non-speech set for the phantom-caption test (PR-05).

Sources, all non-speech:
* noise: MUSAN noise (Freesound recordings, public domain), from the
  FluidInference/musan mirror of OpenSLR SLR17;
* music without vocals: MUSAN music files annotated `N` for vocals, pop,
  rock and electronic preferred over classical, streamed out of the official
  OpenSLR archive (the mirror has no music audio) and stopped once enough is
  extracted, so the 11 GB archive is never stored;
* room tone: synthetic low-level pink noise with occasional clicks and hum,
  standing in for a muted or quiet microphone.

Game audio is not in any of these; it is cut from consented stream
recordings once they exist (docs/LIMITATIONS.md).

Clips are split into a *tuning* half and a *test* half by source file, so no
recording contributes to both. The confidence threshold and the Arabic
block-list are tuned on the tuning half only; PR-05 is reported on the test
half.

    python -m eval.prepare_nonspeech --minutes-per-kind 40
"""
from __future__ import annotations

import argparse
import io
import json
import random
import tarfile
from math import gcd
from pathlib import Path

import numpy as np
import requests
import soundfile as sf
from huggingface_hub import snapshot_download
from scipy.signal import lfilter, resample_poly

from lahja.config import ROOT

SR = 16000
SEED = 4312
MIRROR = "FluidInference/musan"
ARCHIVE = "https://www.openslr.org/resources/17/musan.tar.gz"
MUSIC_PREF = ["fma", "jamendo", "rfm", "fma-western-art", "hd-classical"]
CLIP_S = 30.0


def _to16k(data: np.ndarray, sr: int) -> np.ndarray:
    if data.ndim > 1:
        data = data.mean(axis=1)
    if sr != SR:
        g = gcd(sr, SR)
        data = resample_poly(data, SR // g, sr // g)
    return data.astype(np.float32)


def _clips(audio: np.ndarray) -> list[np.ndarray]:
    n = int(CLIP_S * SR)
    out = [audio[i:i + n] for i in range(0, len(audio) - n // 2, n)]
    return [c for c in out if len(c) >= n // 2]


def noise_files() -> list[tuple[str, np.ndarray]]:
    root = Path(snapshot_download(MIRROR, repo_type="dataset", allow_patterns=["noise/**/*.wav"],
                                  local_dir=ROOT / "data" / "cache" / "musan_mirror"))
    out = []
    for p in sorted((root / "noise").rglob("*.wav")):
        d, sr = sf.read(p, dtype="float32")
        out.append((p.stem, _to16k(d, sr)))
    return out


def instrumental_names() -> list[str]:
    names = []
    for sub in MUSIC_PREF:
        url = f"https://huggingface.co/datasets/{MIRROR}/resolve/main/music/{sub}/ANNOTATIONS"
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        for line in r.text.splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[2] == "N":
                names.append(parts[0])
    return names


def music_files(target_s: float) -> list[tuple[str, np.ndarray]]:
    wanted = instrumental_names()
    rank = {n: i for i, n in enumerate(wanted)}
    got: dict[str, np.ndarray] = {}
    total = 0.0
    with requests.get(ARCHIVE, stream=True, timeout=120) as r:
        r.raise_for_status()
        r.raw.decode_content = True
        with tarfile.open(fileobj=r.raw, mode="r|gz") as tar:
            for m in tar:
                if not m.isfile() or "/music/" not in m.name:
                    if got and "/music/" not in m.name and total >= target_s:
                        break
                    continue
                stem = Path(m.name).stem
                if stem not in rank:
                    continue
                d, sr = sf.read(io.BytesIO(tar.extractfile(m).read()), dtype="float32")
                a = _to16k(d, sr)
                got[stem] = a
                total += len(a) / SR
                if total >= target_s * 1.5:   # some margin for clip trimming
                    break
    return sorted(got.items(), key=lambda kv: rank[kv[0]])


def room_tone(n_files: int, seconds: float, rng: np.random.Generator) -> list[tuple[str, np.ndarray]]:
    out = []
    for i in range(n_files):
        n = int(seconds * SR)
        white = rng.standard_normal(n)
        pink = lfilter([0.049922035, -0.095993537, 0.050612699, -0.004408786], [1, -2.494956002, 2.017265875, -0.522189400], white)
        pink = pink / (np.abs(pink).max() + 1e-9) * 10 ** (rng.uniform(-62, -48) / 20)
        t = np.arange(n) / SR
        hum = 10 ** (rng.uniform(-70, -55) / 20) * np.sin(2 * np.pi * rng.choice([50, 60]) * t)
        a = pink + hum
        for _ in range(int(seconds / 20)):   # occasional desk clicks
            k = rng.integers(0, n - 200)
            a[k:k + 200] += rng.uniform(0.02, 0.08) * np.exp(-np.arange(200) / 30) * rng.choice([-1, 1])
        out.append((f"roomtone-{i:02d}", a.astype(np.float32)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes-per-kind", type=float, default=40.0)
    a = ap.parse_args()
    target = a.minutes_per_kind * 60
    rng = np.random.default_rng(SEED)

    kinds = {
        "noise": noise_files(),
        "music": music_files(target),
        "roomtone": room_tone(max(4, int(target / 300)), 300.0, rng),
    }
    out_dir = ROOT / "data" / "nonspeech"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = {"tune": [], "test": []}
    for kind, files in kinds.items():
        random.Random(SEED).shuffle(files)
        # Split by source file: alternate files between halves until each half has target/2.
        budget = {"tune": target / 2, "test": target / 2}
        for i, (name, audio) in enumerate(files):
            half = "tune" if i % 2 == 0 else "test"
            if budget[half] <= 0:
                half = "test" if half == "tune" else "tune"
            if budget[half] <= 0:
                break
            for j, clip in enumerate(_clips(audio)):
                if budget[half] <= 0:
                    break
                peak = np.abs(clip).max()
                if kind != "roomtone" and peak > 0:
                    clip = clip / peak * 10 ** (rng.uniform(-12, -3) / 20)   # varied but realistic loudness
                cid = f"ns-{kind}-{name}-{j:02d}"
                path = out_dir / f"{cid}.wav"
                sf.write(path, clip, SR, subtype="PCM_16")
                dur = len(clip) / SR
                rows[half].append({"id": cid, "kind": kind, "source": name, "split": half,
                                   "audio": str(path.relative_to(ROOT)), "duration": round(dur, 3),
                                   "licence": {"noise": "Public domain (Freesound via MUSAN)",
                                               "music": "CC licences per MUSAN music/LICENSE",
                                               "roomtone": "Synthetic"}[kind]})
                budget[half] -= dur
    for half, items in rows.items():
        path = ROOT / "data" / "manifests" / f"nonspeech_{half}.jsonl"
        with open(path, "w", encoding="utf-8") as f:
            for r in items:
                f.write(json.dumps(r) + "\n")
        mins = {k: round(sum(r["duration"] for r in items if r["kind"] == k) / 60, 1) for k in kinds}
        print(f"nonspeech_{half}: {len(items)} clips {mins} -> {path.relative_to(ROOT)}")
    srcs = {h: {r["source"] for r in rows[h]} for h in rows}
    assert not (srcs["tune"] & srcs["test"]), "a source file is in both halves"


if __name__ == "__main__":
    main()
