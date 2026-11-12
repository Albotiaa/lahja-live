"""VAD threshold sweep on development data (no decoding, CPU only).

For each Silero threshold: how often speech is detected on the non-speech
tuning half (per hour, by kind) and how much of the reference speech in dev
sessions the detector keeps. Writes results/tables/vad_sweep.json.

    python -m eval.vad_sweep
"""
from __future__ import annotations

import glob
import json

import numpy as np
import soundfile as sf

from lahja.config import ROOT
from lahja.engine.vad import SileroVAD

SR = 16000
THRESHOLDS = [0.5, 0.6, 0.7, 0.8]
DEV = ["gulf_sada22_dev", "egy_casablanca_dev", "msa_fleurs_dev"]


def segments(audio: np.ndarray, thr: float) -> list[tuple[int, int]]:
    vad = SileroVAD(threshold=thr, min_silence_ms=500, speech_pad_ms=200)
    segs, start = [], None
    for i in range(0, len(audio), 1600):
        for ev in vad.process(audio[i:i + 1600]):
            if ev.kind == "start":
                start = ev.sample
            elif start is not None:
                segs.append((start, ev.sample))
                start = None
    if start is not None:
        segs.append((start, len(audio)))
    return segs


def main() -> None:
    ns = [json.loads(l) for l in (ROOT / "data" / "manifests" / "nonspeech_tune.jsonl").read_text().splitlines()]
    sessions = []
    for s in DEV:
        for p in sorted(glob.glob(str(ROOT / "data" / "sessions" / s / f"{s}-s*.json")))[:2]:
            sessions.append(json.loads(open(p).read()))
    rows = []
    for thr in THRESHOLDS:
        trig = {"noise": 0, "music": 0, "roomtone": 0}
        hours = {"noise": 0.0, "music": 0.0, "roomtone": 0.0}
        for r in ns:
            a, _ = sf.read(ROOT / r["audio"], dtype="float32")
            trig[r["kind"]] += len(segments(a, thr))
            hours[r["kind"]] += len(a) / SR / 3600
        covered = total = missed = n_utt = 0
        for sess in sessions:
            a, _ = sf.read(ROOT / sess["audio"], dtype="float32")
            mask = np.zeros(len(a), bool)
            for s0, s1 in segments(a, thr):
                mask[s0:s1] = True
            for u in sess["utterances"]:
                u0, u1 = int(u["offset"] * SR), int((u["offset"] + u["duration"]) * SR)
                c = float(mask[u0:u1].mean())
                covered += c * (u1 - u0)
                total += u1 - u0
                missed += c < 0.5
                n_utt += 1
        rows.append({"threshold": thr, "triggers_per_hour": {k: round(trig[k] / hours[k], 1) for k in trig},
                     "speech_kept": round(covered / total, 4), "utterances_missed": missed, "utterances": n_utt})
        print(rows[-1], flush=True)
    out = ROOT / "results" / "tables" / "vad_sweep.json"
    out.write_text(json.dumps({"data": {"nonspeech": "nonspeech_tune", "speech": [s["session"] for s in sessions]},
                               "rows": rows}, indent=1))


if __name__ == "__main__":
    main()
