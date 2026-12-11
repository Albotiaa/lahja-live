"""Build the three-dialect demo on the project page from the frozen evaluation runs.

No model runs here. For each dialect it takes the first CLIP_S seconds of session s00 of the
test set, exactly as the final evaluation streamed it, and writes:

* site/dialects/<set>.mp3: that audio, cut after the first utterance that ends past MIN_S
  (whole utterances only, about 30 s) and followed by TAIL_S of silence,
* site/dialects.json: the caption timeline of Lahja Live and of Deepgram Nova-3 on that audio
  (what an overlay showed, update by update), the reference transcript, a waveform, and the
  clip's CER and latency next to the full test-set results.

The clip is the start of the first session, not a chosen highlight. Clip numbers cover only the
utterances that lie wholly inside the clip, so they are small samples: the page shows the full
test-set results beside them.

Run: .venv/bin/python scripts/build_dialect_demo.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.metrics import ErrorCounts, Update, replay_timeline, word_latency  # noqa: E402

MIN_S = 28.0     # a clip ends with the first utterance that finishes after this
TAIL_S = 2.5     # silence after the last word, so its captions can arrive
RUNS = ROOT / "results" / "runs"
LAHJA = RUNS / "20261112-164906-stream-final-2724cf6c"
DEEPGRAM = RUNS / "20261112-194105-deepgram-ar-f1b12cb4"
STOCK = RUNS / "20261112-130143-offline-stock-40f0bbe7"
DIALECT = RUNS / "20261112-124021-offline-dialect-bbfcd911"
OUT = ROOT / "site" / "dialects"

SETS = [
    ("gulf_sada22", "Saudi", "Gulf (SADA)", "SADA22 · Saudi TV"),
    ("egy_casablanca", "Egyptian", "Egyptian (Casablanca)", "Casablanca · Egypt"),
    ("gulf_casablanca_uae", "Emirati", "Gulf (Casablanca UAE)", "Casablanca · UAE"),
]


def read_events(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8")]


def updates(events: list[dict], cut: float, until: float) -> list[Update]:
    # only words spoken before the cut: later audio is not in the clip
    return [Update(e["t"], [w["text"] for w in e["commit"] if w["start"] < cut],
                   [w["text"] for w in e["drafts"] if w["start"] < cut])
            for e in events if e["type"] == "update" and e["t"] <= until]


def screen(events: list[dict], cut: float, until: float) -> list[dict]:
    """What the overlay showed: committed words since the last clear plus the draft tail."""
    shown, out = [], []
    for e in events:
        if e.get("t") is None or e["t"] > until:
            continue
        if e["type"] == "clear":
            shown = []
            out.append({"t": round(e["t"], 2), "c": [], "d": []})
        elif e["type"] == "update":
            shown += [w["text"] for w in e["commit"] if w["start"] < cut]
            out.append({"t": round(e["t"], 2), "c": list(shown),
                        "d": [w["text"] for w in e["drafts"] if w["start"] < cut]})
    return out


def clip_scores(events: list[dict], utts: list[dict], cut: float, length: float) -> dict:
    """CER, latency and rewrites of one system over the clip's utterances."""
    # committed words attributed to the clip by their audio time, as in the evaluation
    hyp = [w["text"] for e in events if e["type"] == "update" for w in e["commit"] if w["start"] < cut]
    err = ErrorCounts()
    err.add(" ".join(u["text"] for u in utts), " ".join(hyp))
    tl = replay_timeline(updates(events, cut, cut + 15))
    words = [w for u in utts for w in u["words"]]
    lat = word_latency(tl, [w["text"] for w in words], [w["end"] for w in words]).summary()
    shown = replay_timeline(updates(events, cut, length))
    return {
        "cer": round(100 * err.cer, 1),
        "delay_median": round(lat["draft"]["median"], 2) if lat["draft"]["n"] else None,
        "delay_p95": round(lat["draft"]["p95"], 2) if lat["draft"]["n"] else None,
        "rewritten": round(100 * shown.rewrite_share, 1),
    }


def offline_cer(path: Path, ids: set[str]) -> float:
    err = ErrorCounts()
    for line in path.open(encoding="utf-8"):
        h = json.loads(line)
        if h["id"] in ids:
            err.add(h["ref"], h["hyp"])
    if err.utterances != len(ids):
        raise SystemExit(f"{path}: found {err.utterances} of {len(ids)} utterances")
    return round(100 * err.cer, 1)


def waveform(y: np.ndarray, bars: int = 96) -> list[float]:
    chunks = np.array_split(np.abs(y), bars)
    peaks = np.array([np.sqrt(np.mean(c ** 2)) for c in chunks])
    return [round(float(p), 3) for p in peaks / peaks.max()]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    offline = json.loads((ROOT / "results" / "tables" / "offline_baselines_detail.json").read_text())
    full_rows = {}
    for line in (ROOT / "results" / "tables" / "q3_deepgram_ar.md").read_text().splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) == 7 and cells[1][:1].isdigit():
            full_rows[cells[0]] = cells
    clips = []
    for set_id, label, table_name, source in SETS:
        session = json.loads((ROOT / "data" / "sessions" / set_id / f"{set_id}-s00.json").read_text())
        allu = sorted(session["utterances"], key=lambda u: u["offset"])
        ends = [u["offset"] + u["duration"] for u in allu]
        last = next(i for i, e in enumerate(ends) if e >= MIN_S)
        utts, end = allu[: last + 1], ends[last]
        nxt = allu[last + 1]["offset"] if last + 1 < len(allu) else end + 1.0
        cut = round(min(end + 0.4, (end + nxt) / 2), 2)
        length = round(cut + TAIL_S, 2)
        ids = {u["id"] for u in utts}

        y, sr = sf.read(ROOT / session["audio"], dtype="float32")
        y = np.concatenate([y[: int(cut * sr)], np.zeros(int(TAIL_S * sr), np.float32)])
        mp3 = OUT / f"{set_id}.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(ROOT / session["audio"]), "-af",
                        f"atrim=0:{cut},afade=t=out:st={cut - 0.25}:d=0.25,apad=whole_dur={length},"
                        "loudnorm=I=-18:TP=-1.5", "-ac", "1", "-ar", "44100", "-b:a", "96k", str(mp3)],
                       check=True)

        lahja = read_events(LAHJA / f"events-{set_id}-s00.jsonl")
        deepgram = read_events(DEEPGRAM / f"events-{set_id}-s00.jsonl")
        full = full_rows[table_name]
        base = offline[set_id]
        clips.append({
            "set": set_id,
            "label": label,
            "source": source,
            "audio": f"dialects/{set_id}.mp3",
            "duration": length,
            "utterances": len(utts),
            "reference": [{"t": round(u["offset"], 2), "text": u["text"]} for u in utts],
            "wave": waveform(y),
            "tracks": {"lahja": screen(lahja, cut, length), "deepgram": screen(deepgram, cut, length)},
            "clip": {
                "lahja": clip_scores(lahja, utts, cut, length),
                "deepgram": clip_scores(deepgram, utts, cut, length),
                "stock_cer": offline_cer(STOCK / "hyps.jsonl", ids),
                "dialect_cer": offline_cer(DIALECT / "hyps.jsonl", ids),
            },
            "full": {
                "lahja_cer": full[1], "deepgram_cer": full[2],
                "lahja_delay": full[3], "deepgram_delay": full[4],
                "lahja_rewritten": full[5], "deepgram_rewritten": full[6],
                "stock_cer": f"{100 * base['stock']['estimate']:.1f}",
                "dialect_cer": f"{100 * base['dialect']['estimate']:.1f}",
                "utterances": base["stock"]["n_units"],
            },
        })
    (ROOT / "site" / "dialects.json").write_text(json.dumps({"clips": clips}, ensure_ascii=False))
    for c in clips:
        print(c["label"], c["duration"], "s", c["utterances"], "utts", c["clip"], "| full", {k: v for k, v in c["full"].items()})


if __name__ == "__main__":
    main()
