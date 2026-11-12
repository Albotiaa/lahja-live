"""Streaming test sessions: continuous audio built from test utterances.

The streaming pipeline is measured on long recordings, not isolated clips, so
utterances of one test set are joined into sessions of a few minutes with
pauses between them, like a streamer talking in bursts. Pause lengths are
drawn (seeded) from 0.4 to 1.6 s, so some pauses are shorter than the VAD's
end-of-utterance silence and some longer.

Pauses, lead-in and tail are filled with low-level room tone (pink noise
around -55 dBFS, seeded) rather than digital silence, which would make
end-of-speech detection unrealistically easy (plan critic, protocol change C2).

Each session keeps, per utterance, its offset, reference text and the
forced-aligned word times shifted to session time. Utterances without a
usable alignment are still included (so accuracy covers them) but flagged,
and their words are excluded from latency.

Sessions are written to data/sessions/<set>/<session>.wav + .json and are
deterministic for a given manifest, seed and length.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import lfilter

from lahja.config import ROOT

SR = 16000
SEED = 4312


def room_tone(n: int, rng: np.random.Generator) -> np.ndarray:
    white = rng.standard_normal(n + 2048)
    pink = lfilter([0.049922035, -0.095993537, 0.050612699, -0.004408786],
                   [1, -2.494956002, 2.017265875, -0.522189400], white)[2048:]
    rms = np.sqrt(np.mean(pink ** 2)) + 1e-12
    return (pink / rms * 10 ** (-55 / 20)).astype(np.float32)


def build_sessions(set_id: str, minutes: float, session_min: float = 3.0, require_alignment: bool | None = None) -> list[Path]:
    man = ROOT / "data" / "manifests" / f"{set_id}.jsonl"
    items = [json.loads(l) for l in man.read_text(encoding="utf-8").splitlines()]
    align_path = ROOT / "data" / "manifests" / f"{set_id}.align.jsonl"
    if require_alignment is None:
        require_alignment = not (set_id.endswith("_dev") or set_id.startswith("nonspeech"))
    if require_alignment and not align_path.exists():
        raise FileNotFoundError(f"{align_path.name} missing: latency for {set_id} would silently be empty")
    aligned = {}
    if align_path.exists():
        for l in align_path.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            aligned[r["id"]] = r.get("words")
    rng = random.Random(SEED)
    nrng = np.random.default_rng(SEED)
    order = list(range(len(items)))
    rng.shuffle(order)

    out_dir = ROOT / "data" / "sessions" / set_id
    out_dir.mkdir(parents=True, exist_ok=True)
    paths, budget, k = [], minutes * 60, 0
    idx = 0
    while budget > 0 and idx < len(order):
        parts, utts, t = [room_tone(int(0.8 * SR), nrng)], [], int(0.8 * SR) / SR
        while t < session_min * 60 and idx < len(order) and budget > 0:
            it = items[order[idx]]
            idx += 1
            audio, sr = sf.read(ROOT / it["audio"], dtype="float32")
            words = aligned.get(it["id"])
            utts.append({
                "id": it["id"], "offset": round(t, 3), "duration": it["duration"], "text": it.get("text", ""),
                "kind": it.get("kind"),
                "meta": it.get("meta", {}),
                "words": [{**w, "start": round(w["start"] + t, 3), "end": round(w["end"] + t, 3)} for w in words] if words else None,
            })
            parts.append(audio)
            t += len(audio) / SR
            budget -= len(audio) / SR
            gap_n = int(rng.uniform(0.4, 1.6) * SR)
            parts.append(room_tone(gap_n, nrng))
            t += gap_n / SR
        parts.append(room_tone(int(1.5 * SR), nrng))   # tail so the last utterance closes
        name = f"{set_id}-s{k:02d}"
        wav = out_dir / f"{name}.wav"
        sf.write(wav, np.concatenate(parts), SR, subtype="PCM_16")
        (out_dir / f"{name}.json").write_text(json.dumps({
            "session": name, "set": set_id, "audio": str(wav.relative_to(ROOT)),
            "duration": round(sum(len(p) for p in parts) / SR, 3), "utterances": utts,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        paths.append(out_dir / f"{name}.json")
        k += 1
    return paths
