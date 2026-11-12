"""Build the public test and development sets.

Each set is a seeded random sample of an official split, capped at a target
duration, written as 16 kHz mono WAV plus a JSONL manifest with one line per
utterance: id, set, variety, split, audio path, duration, reference text,
speaker or dialect metadata, source dataset and licence.

Audio stays under data/ (git-ignored, never redistributed); manifests are
tracked so every score can be traced to the exact utterances.

    python -m eval.prepare_public                # all sets
    python -m eval.prepare_public egy_casablanca  # one set
"""
from __future__ import annotations

import argparse
import io
import json
import random
from dataclasses import dataclass
from math import gcd
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import requests
import soundfile as sf
from huggingface_hub import get_token
from scipy.signal import resample_poly

from lahja.config import ROOT

SEED = 4312
SR = 16000
MAX_UTT_S = 30.0


@dataclass(frozen=True)
class SetSpec:
    set_id: str
    variety: str          # gulf | egyptian | msa | codeswitch
    repo: str
    config: str
    split: str
    text_field: str
    target_s: float | None  # None = take the whole split
    licence: str
    meta_fields: tuple[str, ...] = ()


SETS: dict[str, SetSpec] = {s.set_id: s for s in [
    # Test sets (frozen; never used for tuning)
    SetSpec("gulf_sada22", "gulf", "MohamedRashad/SADA22", "default", "test",
            "cleaned_text", 3600, "CC BY-NC-SA 4.0 (SADA, SDAIA)",
            ("speaker_dialect", "speaker_gender", "speaker_age")),
    SetSpec("gulf_casablanca_uae", "gulf", "UBC-NLP/Casablanca", "UAE", "test",
            "transcription", 3600, "CC BY-NC-ND 4.0 (Casablanca)", ("seg_id", "gender")),
    SetSpec("egy_casablanca", "egyptian", "UBC-NLP/Casablanca", "Egypt", "test",
            "transcription", 3600, "CC BY-NC-ND 4.0 (Casablanca)", ("seg_id", "gender")),
    SetSpec("msa_fleurs", "msa", "google/fleurs", "ar_eg", "test",
            "raw_transcription", 3600, "CC BY 4.0 (FLEURS)", ("gender",)),
    SetSpec("cs_mixat_tri", "codeswitch", "sqrk/mixat-tri", "default", "test",
            "transcript", 1800, "CC BY-NC-SA 4.0 (Mixat)", ("language",)),
    # Development sets (for any tuning on speech, e.g. words lost to the cleaner)
    SetSpec("gulf_sada22_dev", "gulf", "MohamedRashad/SADA22", "default", "validation",
            "cleaned_text", 1200, "CC BY-NC-SA 4.0 (SADA, SDAIA)",
            ("speaker_dialect", "speaker_gender", "speaker_age")),
    SetSpec("egy_casablanca_dev", "egyptian", "UBC-NLP/Casablanca", "Egypt", "validation",
            "transcription", 1200, "CC BY-NC-ND 4.0 (Casablanca)", ("seg_id", "gender")),
    SetSpec("msa_fleurs_dev", "msa", "google/fleurs", "ar_eg", "validation",
            "raw_transcription", 1200, "CC BY 4.0 (FLEURS)", ("gender",)),
]}


def _session() -> requests.Session:
    s = requests.Session()
    token = get_token()
    if token:
        s.headers["Authorization"] = f"Bearer {token}"
    return s


def parquet_urls(spec: SetSpec, s: requests.Session) -> list[str]:
    r = s.get(f"https://huggingface.co/api/datasets/{spec.repo}/parquet/{spec.config}/{spec.split}", timeout=60)
    r.raise_for_status()
    return r.json()


def _download(url: str, dest: Path, s: requests.Session) -> Path:
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    with s.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.rename(dest)
    return dest


def _to_16k_mono(data: np.ndarray, sr: int) -> np.ndarray:
    if data.ndim > 1:
        data = data.mean(axis=1)
    if sr != SR:
        g = gcd(sr, SR)
        data = resample_poly(data, SR // g, sr // g)
    return data.astype(np.float32)


def build(spec: SetSpec) -> Path:
    s = _session()
    cache = ROOT / "data" / "cache" / spec.repo.replace("/", "__") / spec.config / spec.split
    files = [_download(u, cache / f"{i:04d}.parquet", s) for i, u in enumerate(parquet_urls(spec, s))]

    # Index every row first (cheap columns only), then sample with a fixed seed.
    rows: list[tuple[int, int]] = []
    for fi, path in enumerate(files):
        n = pq.ParquetFile(path).metadata.num_rows
        rows.extend((fi, ri) for ri in range(n))
    random.Random(SEED).shuffle(rows)

    out_dir = ROOT / "data" / "public" / spec.set_id
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = ROOT / "data" / "manifests" / f"{spec.set_id}.jsonl"
    tables = {fi: pq.read_table(p) for fi, p in enumerate(files)}

    total, kept, skipped = 0.0, [], {"empty_text": 0, "too_long": 0, "unreadable": 0}
    for fi, ri in rows:
        if spec.target_s is not None and total >= spec.target_s:
            break
        rec = {k: v[0] for k, v in tables[fi].slice(ri, 1).to_pydict().items()}
        text = (rec.get(spec.text_field) or "").strip()
        if not text:
            skipped["empty_text"] += 1
            continue
        audio = rec["audio"]
        try:
            data, sr = sf.read(io.BytesIO(audio["bytes"]), dtype="float32")
        except Exception:
            skipped["unreadable"] += 1
            continue
        data = _to_16k_mono(data, sr)
        dur = len(data) / SR
        if dur > MAX_UTT_S or dur < 0.3:
            skipped["too_long"] += 1
            continue
        uid = f"{spec.set_id}-{fi:02d}{ri:06d}"
        wav = out_dir / f"{uid}.wav"
        sf.write(wav, data, SR, subtype="PCM_16")
        meta = {k: rec.get(k) for k in spec.meta_fields}
        kept.append({
            "id": uid, "set": spec.set_id, "variety": spec.variety, "split": spec.split,
            "audio": str(wav.relative_to(ROOT)), "duration": round(dur, 3), "text": text,
            "meta": meta, "source": f"hf:{spec.repo}/{spec.config}/{spec.split}#row{fi}:{ri}",
            "licence": spec.licence,
        })
        total += dur

    with open(manifest, "w", encoding="utf-8") as f:
        for k in kept:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
    print(f"{spec.set_id}: {len(kept)} utterances, {total / 60:.1f} min, skipped {skipped} -> {manifest.relative_to(ROOT)}")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sets", nargs="*", default=list(SETS))
    args = ap.parse_args()
    for name in args.sets:
        build(SETS[name])


if __name__ == "__main__":
    main()
