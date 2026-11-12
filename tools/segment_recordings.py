"""Cut consented stream recordings into speech segments and draft transcripts.

For each recording in data/manifests/own_recordings_raw.jsonl: Silero VAD
finds speech with a permissive setting (threshold 0.3, 300 ms padding, so
the reference is not limited to what the pipeline's own VAD keeps), segments
are merged up to 25 s at pauses, and a draft transcript is written by a model
that is *not* one of the compared systems (Whisper large-v3, converted to
models/mlx/large-v3), so corrected references do not favour any system
(protocol C12). Long non-speech stretches are saved only as *candidates*;
they enter the non-speech set after the student confirms them by listening.

    python -m tools.segment_recordings
"""
from __future__ import annotations

import json

import numpy as np
import soundfile as sf

from lahja import config as C
from lahja.backends.mlx_backend import MLXBackend
from lahja.engine.vad import SileroVAD

SR = 16000
MAX_SEG_S = 25.0
MIN_NONSPEECH_S = 20.0


def speech_regions(audio: np.ndarray) -> list[tuple[int, int]]:
    vad = SileroVAD(threshold=0.3, min_silence_ms=400, speech_pad_ms=300)
    regions, start = [], None
    for i in range(0, len(audio), 1600):
        for ev in vad.process(audio[i:i + 1600]):
            if ev.kind == "start":
                start = ev.sample
            elif start is not None:
                regions.append((start, ev.sample))
                start = None
    if start is not None:
        regions.append((start, len(audio)))
    # Merge neighbours into segments of at most MAX_SEG_S.
    merged: list[list[int]] = []
    for s, e in regions:
        if merged and (e - merged[-1][0]) / SR <= MAX_SEG_S and (s - merged[-1][1]) / SR < 1.0:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    out = []
    for s, e in merged:   # split any region still longer than the limit
        while (e - s) / SR > MAX_SEG_S:
            out.append((s, s + int(MAX_SEG_S * SR)))
            s += int(MAX_SEG_S * SR)
        out.append((s, e))
    return out


def main() -> None:
    raw = C.ROOT / "data" / "manifests" / "own_recordings_raw.jsonl"
    if not raw.exists():
        raise SystemExit("No recordings yet: run `python -m tools.record_live ingest` first.")
    recs = [json.loads(l) for l in raw.read_text(encoding="utf-8").splitlines() if l.strip()]
    drafts_path = C.ROOT / "data" / "manifests" / "own_drafts.jsonl"
    done = set()
    if drafts_path.exists():
        done = {json.loads(l)["recording"] for l in drafts_path.read_text(encoding="utf-8").splitlines() if l.strip()}
    cfg = C.load()
    drafter = C.ROOT / "models" / "mlx" / "large-v3"
    if not (drafter / "weights.safetensors").exists():
        raise SystemExit("neutral drafter missing: convert openai/whisper-large-v3 to models/mlx/large-v3 "
                         "(python -m tools.convert_mlx models/hf/openai__whisper-large-v3 models/mlx/large-v3)")
    backend = MLXBackend(cfg, model_path=str(drafter))
    seg_dir = C.ROOT / "data" / "recordings" / "segments"
    ns_dir = C.ROOT / "data" / "recordings" / "nonspeech"
    seg_dir.mkdir(parents=True, exist_ok=True)
    ns_dir.mkdir(parents=True, exist_ok=True)
    with open(drafts_path, "a", encoding="utf-8") as out, \
         open(C.ROOT / "data" / "manifests" / "own_nonspeech_candidates.jsonl", "a", encoding="utf-8") as ns:
        for rec in recs:
            if rec["audio"] in done:
                continue
            audio, sr = sf.read(C.ROOT / rec["audio"], dtype="float32")
            regions = speech_regions(audio)
            prev_end = 0
            for k, (s, e) in enumerate(regions):
                if (s - prev_end) / SR >= MIN_NONSPEECH_S:
                    p = ns_dir / f"{rec['creator']}-{rec['audio'].split('/')[-1][:-4]}-ns{k:03d}.wav"
                    sf.write(p, audio[prev_end:s], SR, subtype="PCM_16")
                    ns.write(json.dumps({"creator": rec["creator"], "recording": rec["audio"], "audio": str(p.relative_to(C.ROOT)),
                                         "start": round(prev_end / SR, 2), "duration": round((s - prev_end) / SR, 1),
                                         "verified": False}) + "\n")
                prev_end = e
                seg = audio[s:e]
                if len(seg) < 0.5 * SR:
                    continue
                sid = f"{rec['creator']}-{rec['audio'].split('/')[-1][:-4]}-{k:04d}"
                p = seg_dir / f"{sid}.wav"
                sf.write(p, seg, SR, subtype="PCM_16")
                draft = backend.decode(seg, align=False).text   # drafter: Whisper large-v3 (not compared)
                out.write(json.dumps({"id": sid, "recording": rec["audio"], "creator": rec["creator"],
                                      "dialect": rec.get("dialect"), "audio": str(p.relative_to(C.ROOT)),
                                      "start": round(s / SR, 2), "duration": round(len(seg) / SR, 2),
                                      "draft": draft}, ensure_ascii=False) + "\n")
            print(f"{rec['audio']}: {len(regions)} speech segments")


if __name__ == "__main__":
    main()
