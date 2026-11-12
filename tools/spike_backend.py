"""Phase 0 spike: how long does one decoding pass take on this machine, and
are word timings sane?

For a sample of clips from a manifest, decode prefixes of increasing length
(as the streaming engine does with a growing buffer) and record wall time per
pass. Writes results/spike/<backend>_<model>.json and prints a summary.

    python -m tools.spike_backend data/manifests/egy_casablanca.jsonl --n 12
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from lahja import config as C
from lahja.backends.base import make_backend

LENGTHS = [1.0, 2.0, 4.0, 8.0, 12.0, 15.0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", type=Path)
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--model", default=None, help="override model.mlx_path")
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args()

    cfg = C.load(sets=a.set)
    if a.model:
        cfg["model"]["mlx_path"] = a.model
    backend = make_backend(cfg)
    backend.warmup()
    backend.warmup()

    items = [json.loads(l) for l in a.manifest.read_text(encoding="utf-8").splitlines()]
    # Longest clips first so that every prefix length is available.
    items.sort(key=lambda r: -r["duration"])
    items = items[: a.n]

    rows, timing_problems = [], []
    for it in items:
        audio, sr = sf.read(C.ROOT / it["audio"], dtype="float32")
        assert sr == 16000
        for L in LENGTHS:
            if L > len(audio) / sr + 0.01:
                continue
            seg = audio[: int(L * sr)]
            res = backend.decode(seg)
            rows.append({"id": it["id"], "len_s": L, "seconds": res.seconds, "n_words": len(res.words)})
        # Timing sanity on the full clip.
        res = backend.decode(audio)
        dur = len(audio) / sr
        starts = [w.start for w in res.words]
        if any(b < a_ - 0.05 for a_, b in zip(starts, starts[1:])):
            timing_problems.append((it["id"], "non-monotonic starts"))
        if res.words and (res.words[-1].end > dur + 0.1 or res.words[0].start < -0.01):
            timing_problems.append((it["id"], f"outside audio: {res.words[0].start:.2f}-{res.words[-1].end:.2f} of {dur:.2f}"))

    summary = {}
    for L in LENGTHS:
        xs = [r["seconds"] for r in rows if r["len_s"] == L]
        if xs:
            summary[str(L)] = {"n": len(xs), "median_s": round(statistics.median(xs), 3),
                               "max_s": round(max(xs), 3)}
    out = {
        "backend": backend.name, "model": cfg["model"]["mlx_path"], "machine": platform.machine(),
        "platform": platform.platform(), "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "manifest": str(a.manifest), "summary": summary, "timing_problems": timing_problems, "rows": rows,
    }
    dst = C.ROOT / "results" / "spike" / f"{backend.name}_{Path(cfg['model']['mlx_path']).name}.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(summary, indent=1))
    print("timing problems:", timing_problems or "none")
    print("->", dst.relative_to(C.ROOT))


if __name__ == "__main__":
    main()
