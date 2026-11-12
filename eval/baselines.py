"""Offline baselines: decode every utterance of the test manifests in one pass
(no streaming, no VAD, no cleaner) and score CER/WER per set.

These are systems 1 and 2 of the four-system comparison (report Section 3.1.6):
stock Whisper large-v3-turbo and the dialect checkpoint, both offline. The
same decoding settings are used for both (greedy, Arabic, no timestamps).

    python -m eval.baselines --model models/mlx/turbo-stock --name stock
    python -m eval.baselines --model models/mlx/turbo-dialectal-v2 --name dialect
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
from pathlib import Path

import soundfile as sf

from eval.metrics import ErrorCounts, utterance_cer
from eval.runs import finish, new_run
from lahja import config as C
from lahja.backends.mlx_backend import MLXBackend

TEST_SETS = ["gulf_sada22", "gulf_casablanca_uae", "egy_casablanca", "msa_fleurs", "cs_mixat_tri"]


def bootstrap_cer(rows: list[dict], n: int = 2000, seed: int = 4312, cluster: str | None = None) -> tuple[float, float]:
    """95% percentile bootstrap CI of pooled CER. With `cluster`, whole
    clusters (speaker, recording) are resampled instead of utterances."""
    rng = random.Random(seed)
    groups: dict[str, list[dict]] = {}
    for r in rows:
        key = str(r.get(cluster)) if cluster else r["id"]
        groups.setdefault(key, []).append(r)
    keys = list(groups)
    stats = []
    for _ in range(n):
        e = t = 0
        for k in (rng.choice(keys) for _ in keys):
            for r in groups[k]:
                e += r["char_edits"]
                t += r["char_ref"]
        stats.append(e / t if t else float("nan"))
    stats.sort()
    return stats[int(0.025 * n)], stats[int(0.975 * n) - 1]


def run_set(backend: MLXBackend, set_id: str, out, limit: int | None) -> dict:
    items = [json.loads(l) for l in (C.ROOT / "data" / "manifests" / f"{set_id}.jsonl").read_text(encoding="utf-8").splitlines()]
    if limit:
        items = items[:limit]
    ec = ErrorCounts()
    rows, failures = [], []
    for it in items:
        try:
            audio, sr = sf.read(C.ROOT / it["audio"], dtype="float32")
            res = backend.decode(audio, align=False)
        except Exception as exc:  # counted and reported, never dropped silently
            failures.append({"id": it["id"], "error": repr(exc)})
            continue
        ec.add(it["text"], res.text)
        edits, ref_len = utterance_cer(it["text"], res.text)
        row = {"id": it["id"], "set": set_id, "ref": it["text"], "hyp": res.text,
               "char_edits": edits, "char_ref": ref_len, "decode_s": round(res.seconds, 3),
               "no_speech_skip": res.extra.get("no_speech_skip"), "compression_ratio": round(res.compression_ratio, 3),
               "duration": it["duration"], "meta": it.get("meta", {})}
        rows.append(row)
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
    per_utt = [r["char_edits"] / r["char_ref"] for r in rows if r["char_ref"]]
    lo, hi = bootstrap_cer(rows) if rows else (float("nan"), float("nan"))
    return {
        "utterances": len(items), "scored": len(rows), "failures": failures,
        "audio_min": round(sum(r["duration"] for r in rows) / 60, 1),
        "cer": round(ec.cer, 4), "wer": round(ec.wer, 4),
        "cer_ci95_utterance_bootstrap": [round(lo, 4), round(hi, 4)],
        "cer_mean_per_utterance": round(statistics.fmean(per_utt), 4) if per_utt else None,
        "no_speech_skips": sum(1 for r in rows if r["no_speech_skip"]),
        "loops_cr_gt_2.4": sum(1 for r in rows if r["compression_ratio"] > 2.4),
        "rtf": round(sum(r["decode_s"] for r in rows) / max(1e-9, sum(r["duration"] for r in rows)), 4),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--sets", nargs="*", default=TEST_SETS)
    ap.add_argument("--limit", type=int, default=None, help="first N utterances per set (smoke test)")
    a = ap.parse_args()

    cfg = C.load()
    cfg["model"]["mlx_path"] = a.model
    run_dir = new_run(f"offline-{a.name}", cfg, {"system": f"offline {a.name}", "sets": a.sets, "limit": a.limit})
    backend = MLXBackend(cfg)
    backend.warmup()
    metrics = {"system": f"offline-{a.name}", "model": a.model, "sets": {}}
    with open(run_dir / "hyps.jsonl", "w", encoding="utf-8") as out:
        for set_id in a.sets:
            if not (C.ROOT / "data" / "manifests" / f"{set_id}.jsonl").exists():
                metrics["sets"][set_id] = {"missing": True}
                print(f"{set_id}: manifest missing, skipped")
                continue
            m = run_set(backend, set_id, out, a.limit)
            metrics["sets"][set_id] = m
            print(f"{set_id}: CER {m['cer']:.3f} WER {m['wer']:.3f} ({m['scored']}/{m['utterances']}, {m['audio_min']} min)")
    finish(run_dir, metrics)
    print("->", Path(run_dir).relative_to(C.ROOT))


if __name__ == "__main__":
    main()
