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
from eval.runs import finish, new_run, require_clean
from eval.sessions import build_sessions
from eval.stats import poisson_ci
from eval.stream_eval import INTEGRITY_KEYS, _which, _windows, integrity
from lahja import config as C


def count_phantoms(events: list[dict], utts: list[dict] | None = None) -> dict:
    """Phantom captions = closed VAD utterances during which any word was shown
    (draft or committed), plus a trailing open one. Each is attributed to the
    clip it came from (by the audio time of its first word), and the time with
    any text on screen (first word until the overlay is cleared) is summed."""
    windows = _windows(utts) if utts else None
    captions, words, shown_utt, first_t = 0, 0, False, None
    by_clip: dict[int, int] = {}
    on_screen, shown_since = 0.0, None

    def close():
        nonlocal captions, shown_utt, first_t
        if shown_utt:
            captions += 1
            if windows is not None and first_t is not None:
                k = _which(windows, first_t)
                by_clip[k] = by_clip.get(k, 0) + 1
        shown_utt, first_t = False, None

    for e in events:
        if e.get("type") == "clear":
            if shown_since is not None and e.get("t") is not None:
                on_screen += e["t"] - shown_since
                shown_since = None
            continue
        if e.get("type") != "update":
            continue
        ws = e["commit"] + e["drafts"]
        if ws:
            shown_utt = True
            if first_t is None:
                first_t = next((w["start"] for w in ws if w.get("start") is not None), e.get("audio_end_s"))
            if shown_since is None and e.get("t") is not None:
                shown_since = e["t"]
        words += len(e["commit"])
        if e.get("kind") == "final":
            close()
    close()
    if shown_since is not None and events:
        on_screen += max(0.0, (events[-1].get("t") or shown_since) - shown_since)
    out = {"captions": captions, "committed_words": words, "on_screen_s": round(on_screen, 2)}
    if utts:
        out["by_kind"] = {}
        out["sources_with_phantom"] = sorted({utts[k]["id"].rsplit("-", 1)[0] for k in by_clip})
        for k, n in by_clip.items():
            kind = utts[k].get("kind") or "unknown"
            out["by_kind"][kind] = out["by_kind"].get(kind, 0) + n
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["tune", "test"], required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--minutes", type=float, default=None, help="default: the whole split")
    ap.add_argument("--config", action="append", default=[])
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--allow-dirty", action="store_true", help="run from uncommitted code (not reportable)")
    a = ap.parse_args()

    require_clean(a.allow_dirty)
    set_id = f"nonspeech_{a.split}"
    cfg = C.load(*a.config, sets=a.set)
    run_dir = new_run(f"phantom-{a.name}", cfg, {"system": "lahja-streaming", "split": set_id, "sets": [set_id],
                                                  "configs": a.config, "overrides": a.set})
    rows = []
    with server(a.set, a.config, log_path=run_dir / "server.log") as base:
        total_min = a.minutes or sum(json.loads(l)["duration"] for l in
                                     (C.ROOT / "data" / "manifests" / f"{set_id}.jsonl").read_text().splitlines()) / 60 + 1
        for sp in build_sessions(set_id, total_min, session_min=10.0):
            sess = json.loads(sp.read_text(encoding="utf-8"))
            log_name = f"{run_dir.name}-{sess['session']}"
            res = asyncio.run(replay(base, load_audio(C.ROOT / sess["audio"]), log_name=log_name))
            c = count_phantoms(res.events, sess["utterances"])
            kinds = sorted({u.get("kind") for u in sess["utterances"]})
            content_s = sum(u["duration"] for u in sess["utterances"])   # non-speech clips only, not inserted pauses
            rows.append({"session": sess["session"], "audio_s": sess["duration"], "content_s": round(content_s, 2),
                         "kinds": kinds, **c,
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
    hours = sum(r["content_s"] for r in rows) / 3600
    k = sum(r["captions"] for r in rows)
    pci = poisson_ci(k, hours) if hours else None
    by_kind: dict[str, int] = {}
    for r in rows:
        for kind, n in r.get("by_kind", {}).items():
            by_kind[kind] = by_kind.get(kind, 0) + n
    metrics = {
        "split": set_id, "hours": round(hours, 3),
        "poisson": pci,
        "pr05_verdict": (("met" if pci["upper95_one_sided"] <= 1.0 else "not met" if pci["lower95_one_sided"] > 1.0
                          else "consistent with target, not demonstrated") if pci else None),
        "by_kind": by_kind,
        "sources_with_phantom": sorted({s for r in rows for s in r.get("sources_with_phantom", [])}),
        "on_screen_share": round(sum(r["on_screen_s"] for r in rows) / (hours * 3600), 5) if hours else None,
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
