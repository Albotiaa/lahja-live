"""Streaming evaluation: replay test sessions through the live pipeline at
real-time speed and measure accuracy, latency and stability (PR-01 to PR-04).

One run = one server configuration. The server runs in its own process; the
harness plays each session into the audio socket in 100 ms frames and records
every caption message on the capture clock (eval/replay.py).

Per session and pooled per set:
* CER/WER of the committed captions against the joined reference (after the
  cleaner, i.e. what viewers see);
* draft and commit latency per matched reference word (median, p95), with the
  share of reference words matched;
* rewritten-word share (PR-04);
* decoding passes, errors, and the worst frame-send lag of the harness (a
  check that the client kept real time).

Everything needed to recompute the numbers (caption events, raw engine log,
config) is written to the run directory.

    python -m eval.stream_eval --sets egy_casablanca --minutes 10 --name baseline
    python -m eval.stream_eval --sets egy_casablanca --minutes 10 --name hold03 --set streaming.draft_holdback_s=0.3
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import statistics
from pathlib import Path

from eval.metrics import ErrorCounts, replay_timeline, word_latency
from eval.replay import load_audio, replay, server
from eval.runs import finish, new_run
from eval.sessions import build_sessions
from lahja import config as C


# Reference word times are trusted for latency only if the forced alignment
# was confident and plausible. Rule fixed before any streaming result existed
# (about 4% of words fail it on the Gulf and Egyptian sets).
MIN_ALIGN_SCORE = -4.0
MAX_WORD_S = 2.0


def trusted(w: dict) -> bool:
    return w.get("score", 0.0) >= MIN_ALIGN_SCORE and (w["end"] - w["start"]) <= MAX_WORD_S


def score_session(sess: dict, res) -> dict:
    ref_text = " ".join(u["text"] for u in sess["utterances"])
    hyp_text = res.committed_text()
    ec = ErrorCounts()
    ec.add(ref_text, hyp_text)
    tl = replay_timeline(res.updates())
    ref_words, ref_ends, ref_ok, unaligned = [], [], [], 0
    for u in sess["utterances"]:
        if u["words"]:
            ref_words += [w["text"] for w in u["words"]]
            ref_ends += [w["end"] for w in u["words"]]
            ref_ok += [trusted(w) for w in u["words"]]
        else:
            unaligned += 1
    lat = word_latency(tl, ref_words, ref_ends, ref_ok) if ref_words else None
    return {
        "session": sess["session"], "audio_s": sess["duration"], "utterances": len(sess["utterances"]),
        "unaligned_utterances": unaligned, "untrusted_ref_words": ref_ok.count(False),
        "char_edits": ec.char_edits, "char_ref": ec.char_ref, "word_edits": ec.word_edits, "word_ref": ec.word_ref,
        "cer": round(ec.cer, 4), "wer": round(ec.wer, 4),
        "latency": lat.summary() if lat else None,
        "draft_lat": lat.draft if lat else [], "commit_lat": lat.commit if lat else [],
        "appeared": tl.appeared, "retracted": tl.retracted, "rewrite_share": round(tl.rewrite_share, 4),
        **integrity(res), "dropped": res.summary["dropped"], "send_lag_max_s": round(res.send_lag_max_s, 3),
        "hyp": hyp_text, "ref": ref_text,
    }


INTEGRITY_KEYS = ("errors", "decode_failures", "dropped_finals", "undecoded_finals")


def integrity(res) -> dict:
    """Counts that must be zero for a session's numbers to be valid. Read
    strictly: a missing key is an error, never a silent zero."""
    s = res.summary
    out = {"passes": s["passes"], **{k: s[k] for k in INTEGRITY_KEYS},
           "no_speech_skips": s.get("no_speech_skips", 0), "hub_dropped": res.hub_dropped}
    return out


def pct(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))], 3)


def pool(rows: list[dict]) -> dict:
    ce, cr = sum(r["char_edits"] for r in rows), sum(r["char_ref"] for r in rows)
    we, wr = sum(r["word_edits"] for r in rows), sum(r["word_ref"] for r in rows)
    d = [x for r in rows for x in r["draft_lat"]]
    c = [x for r in rows for x in r["commit_lat"]]
    ref_words = sum((r["latency"] or {}).get("reference_words", 0) for r in rows)
    app, ret = sum(r["appeared"] for r in rows), sum(r["retracted"] for r in rows)
    return {
        "sessions": len(rows), "audio_min": round(sum(r["audio_s"] for r in rows) / 60, 1),
        "cer": round(ce / cr, 4) if cr else None, "wer": round(we / wr, 4) if wr else None,
        "draft_latency_s": {"median": round(statistics.median(d), 3) if d else None, "p95": pct(d, 0.95), "n": len(d)},
        "commit_latency_s": {"median": round(statistics.median(c), 3) if c else None, "p95": pct(c, 0.95), "n": len(c)},
        "matched_share": round(len(c) / ref_words, 4) if ref_words else None,
        "rewrite_share": round(ret / app, 4) if app else None,
        "passes": sum(r["passes"] for r in rows),
        **{k: sum(r[k] for r in rows) for k in (*INTEGRITY_KEYS, "no_speech_skips", "hub_dropped")},
        "valid": all(r[k] == 0 for r in rows for k in (*INTEGRITY_KEYS, "hub_dropped"))
                 and max(r["send_lag_max_s"] for r in rows) < 0.5,
        "send_lag_max_s": max(r["send_lag_max_s"] for r in rows),
        "unaligned_utterances": sum(r["unaligned_utterances"] for r in rows),
    }


async def run_sessions(base: str, sessions: list[Path], run_dir: Path) -> list[dict]:
    rows = []
    for sp in sessions:
        sess = json.loads(sp.read_text(encoding="utf-8"))
        audio = load_audio(C.ROOT / sess["audio"])
        log_name = f"{run_dir.name}-{sess['session']}"
        res = await replay(base, audio, log_name=log_name)
        row = score_session(sess, res)
        rows.append(row)
        with open(run_dir / f"events-{sess['session']}.jsonl", "w", encoding="utf-8") as f:
            for e in res.events:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        raw = C.ROOT / "results" / "live_logs" / f"{log_name}.jsonl"
        if raw.exists():
            shutil.move(raw, run_dir / f"raw-{sess['session']}.jsonl")
        lat = row["latency"] or {}
        print(f"  {sess['session']}: CER {row['cer']:.3f} draft {lat.get('draft', {}).get('median')} "
              f"commit {lat.get('commit', {}).get('median')} rewrite {row['rewrite_share']:.3f} "
              f"lag {row['send_lag_max_s']}s", flush=True)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", nargs="+", required=True)
    ap.add_argument("--minutes", type=float, default=10.0, help="audio per set")
    ap.add_argument("--session-min", type=float, default=5.0)
    ap.add_argument("--name", required=True)
    ap.add_argument("--config", action="append", default=[])
    ap.add_argument("--set", action="append", default=[], help="config override section.key=value")
    a = ap.parse_args()

    cfg = C.load(*a.config, sets=a.set)
    run_dir = new_run(f"stream-{a.name}", cfg, {"system": "lahja-streaming", "sets": a.sets,
                                                 "minutes_per_set": a.minutes, "overrides": a.set})
    metrics = {"system": f"stream-{a.name}", "overrides": a.set, "sets": {}}
    all_rows = []
    with server(a.set, a.config, log_path=run_dir / "server.log") as base:
        for set_id in a.sets:
            sessions = build_sessions(set_id, a.minutes, a.session_min)
            print(f"{set_id}: {len(sessions)} sessions", flush=True)
            rows = asyncio.run(run_sessions(base, sessions, run_dir))
            for r in rows:
                r["set"] = set_id
            all_rows += rows
            metrics["sets"][set_id] = pool(rows)
            m = metrics["sets"][set_id]
            print(f"{set_id}: CER {m['cer']} draft {m['draft_latency_s']} commit {m['commit_latency_s']} "
                  f"rewrite {m['rewrite_share']} matched {m['matched_share']}", flush=True)
    with open(run_dir / "sessions.jsonl", "w", encoding="utf-8") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    metrics["all"] = pool(all_rows)
    finish(run_dir, metrics)
    print("->", run_dir.relative_to(C.ROOT))


if __name__ == "__main__":
    main()
