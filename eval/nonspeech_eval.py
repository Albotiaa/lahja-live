"""Phantom captions on non-speech audio (PR-05).

Replays one half of the non-speech set (nonspeech_tune or nonspeech_test)
through the live pipeline at real time and counts what reaches the screen:

* phantom captions = closed VAD utterances during which any word was shown
  (as a draft or committed), plus a trailing open one;
* phantom words = committed words, and the share of audio time with text on
  screen.

Rates are per hour of non-speech audio. The raw engine logs (words with
probabilities, before the cleaner) are kept so eval/tune_cleaner.py can
re-apply the cleaner offline with other thresholds and block-lists.

    python -m eval.nonspeech_eval --split tune --name ns-tune-baseline
    python -m eval.nonspeech_eval --split test --name ns-test --set cleaner.min_word_prob=0.4
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil

from eval.replay import load_audio, replay, server
from eval.runs import finish, new_run
from eval.sessions import build_sessions
from eval.stream_eval import INTEGRITY_KEYS, integrity
from lahja import config as C


def count_phantoms(events: list[dict]) -> dict:
    captions, words, shown_utt = 0, 0, False
    for e in events:
        if e.get("type") != "update":
            continue
        if e["commit"] or e["drafts"]:
            shown_utt = True
        words += len(e["commit"])
        if e.get("kind") == "final":
            captions += int(shown_utt)
            shown_utt = False
    captions += int(shown_utt)
    return {"captions": captions, "committed_words": words}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["tune", "test"], required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--minutes", type=float, default=60.0)
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args()

    set_id = f"nonspeech_{a.split}"
    cfg = C.load(sets=a.set)
    run_dir = new_run(f"phantom-{a.name}", cfg, {"system": "lahja-streaming", "split": set_id, "overrides": a.set})
    rows = []
    with server(a.set, log_path=run_dir / "server.log") as base:
        for sp in build_sessions(set_id, a.minutes, session_min=10.0):
            sess = json.loads(sp.read_text(encoding="utf-8"))
            log_name = f"{run_dir.name}-{sess['session']}"
            res = asyncio.run(replay(base, load_audio(C.ROOT / sess["audio"]), log_name=log_name))
            c = count_phantoms(res.events)
            kinds = sorted({u.get("kind") for u in sess["utterances"]})
            rows.append({"session": sess["session"], "audio_s": sess["duration"], "kinds": kinds, **c,
                         **integrity(res), "dropped": res.summary["dropped"],
                         "send_lag_max_s": round(res.send_lag_max_s, 3)})
            with open(run_dir / f"events-{sess['session']}.jsonl", "w", encoding="utf-8") as f:
                for e in res.events:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")
            raw = C.ROOT / "results" / "live_logs" / f"{log_name}.jsonl"
            if raw.exists():
                shutil.move(raw, run_dir / f"raw-{sess['session']}.jsonl")
            print(f"  {sess['session']}: {c['captions']} phantom captions, {c['committed_words']} words "
                  f"in {sess['duration'] / 60:.1f} min", flush=True)
    hours = sum(r["audio_s"] for r in rows) / 3600
    metrics = {
        "split": set_id, "hours": round(hours, 3),
        "phantom_captions": sum(r["captions"] for r in rows),
        "phantom_captions_per_hour": round(sum(r["captions"] for r in rows) / hours, 2) if hours else None,
        "phantom_words_per_hour": round(sum(r["committed_words"] for r in rows) / hours, 2) if hours else None,
        **{k: sum(r[k] for r in rows) for k in (*INTEGRITY_KEYS, "no_speech_skips", "hub_dropped")},
        "valid": all(r[k] == 0 for r in rows for k in (*INTEGRITY_KEYS, "hub_dropped")),
        "sessions": rows,
    }
    finish(run_dir, metrics)
    print(f"{set_id}: {metrics['phantom_captions_per_hour']} phantom captions per hour -> {run_dir.relative_to(C.ROOT)}")


if __name__ == "__main__":
    main()
