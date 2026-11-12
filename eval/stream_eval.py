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

from rapidfuzz.distance import Levenshtein

from eval.metrics import ErrorCounts, replay_timeline, utterance_cer, word_latency
from eval.replay import load_audio, replay, server
from eval.runs import finish, new_run, require_clean
from eval.sessions import build_sessions
from eval.stats import block_bootstrap, make_blocks
from lahja import config as C
from lahja.delivery.normalise import for_scoring


# Reference word times are trusted for latency only if the forced alignment
# was confident and plausible. Rule fixed before any streaming result existed
# (about 4% of words fail it on the Gulf and Egyptian sets).
MIN_ALIGN_SCORE = -4.0
MAX_WORD_S = 2.0


def trusted(w: dict) -> bool:
    return w.get("score", 0.0) >= MIN_ALIGN_SCORE and (w["end"] - w["start"]) <= MAX_WORD_S


def _windows(utts: list[dict]) -> list[tuple[float, float]]:
    """Each utterance owns the audio from halfway through the pause before it
    to halfway through the pause after it."""
    out = []
    for i, u in enumerate(utts):
        lo = 0.0 if i == 0 else (utts[i - 1]["offset"] + utts[i - 1]["duration"] + u["offset"]) / 2
        hi = float("inf") if i == len(utts) - 1 else (u["offset"] + u["duration"] + utts[i + 1]["offset"]) / 2
        out.append((lo, hi))
    return out


def _which(windows: list[tuple[float, float]], t: float) -> int:
    for i, (lo, hi) in enumerate(windows):
        if lo <= t < hi:
            return i
    return len(windows) - 1


# Display time is about a second behind speech; churn (rewrites) is attributed
# to the utterance being spoken roughly this long before it appeared.
CHURN_LAG_S = 1.0


def score_session(sess: dict, res) -> dict:
    utts = sess["utterances"]
    ref_text = " ".join(u["text"] for u in utts)
    hyp_text = res.committed_text()
    ec = ErrorCounts()
    ec.add(ref_text, hyp_text)
    tl = replay_timeline(res.updates())
    ref_words, ref_ends, ref_ok, ref_utt, unaligned = [], [], [], [], 0
    for i, u in enumerate(utts):
        if u["words"]:
            ref_words += [w["text"] for w in u["words"]]
            ref_ends += [w["end"] for w in u["words"]]
            ref_ok += [trusted(w) for w in u["words"]]
            ref_utt += [i] * len(u["words"])
        else:
            unaligned += 1
    lat = word_latency(tl, ref_words, ref_ends, ref_ok) if ref_words else None

    # Per-utterance records: committed words attributed by their audio time,
    # so CIs can be computed by resampling blocks of utterances.
    win = _windows(utts)
    per = [{"offset": u["offset"], "duration": u["duration"], "hyp": [], "draft": [], "commit": [],
            "app": 0, "ret": 0} for u in utts]
    unattributed = 0
    for e in res.events:
        if e.get("type") != "update":
            continue
        for w in e["commit"]:
            if w.get("start") is None or w.get("end") is None:
                unattributed += 1
                continue
            per[_which(win, (w["start"] + w["end"]) / 2)]["hyp"].append(w["text"])
    if lat:
        for d, c, r in zip(lat.draft, lat.commit, lat.ref_idx):
            per[ref_utt[r]]["draft"].append(d)
            per[ref_utt[r]]["commit"].append(c)
    for t_, app, ret in tl.churn:
        k = _which(win, t_ - CHURN_LAG_S)
        per[k]["app"] += app
        per[k]["ret"] += ret
    utt_edits = 0
    for u, rec in zip(utts, per):
        hyp = " ".join(rec.pop("hyp"))
        ce, cr = utterance_cer(u["text"], hyp)
        rw, hw = for_scoring(u["text"]).split(), for_scoring(hyp).split()
        rec.update(ce=ce, cr=cr, we=Levenshtein.distance(rw, hw), wr=len(rw))
        utt_edits += ce
    return {
        "session": sess["session"], "audio_s": sess["duration"], "utterances": len(utts),
        "unaligned_utterances": unaligned, "untrusted_ref_words": ref_ok.count(False),
        "char_edits": ec.char_edits, "char_ref": ec.char_ref, "word_edits": ec.word_edits, "word_ref": ec.word_ref,
        "cer": round(ec.cer, 4), "wer": round(ec.wer, 4),
        "utterance_cer": round(utt_edits / max(1, sum(r["cr"] for r in per)), 4),
        "unattributed_words": unattributed,
        "latency": lat.summary() if lat else None,
        "draft_lat": lat.draft if lat else [], "commit_lat": lat.commit if lat else [],
        "appeared": tl.appeared, "retracted": tl.retracted, "rewrite_share": round(tl.rewrite_share, 4),
        **integrity(res), "dropped": res.summary["dropped"], "send_lag_max_s": round(res.send_lag_max_s, 3),
        "utts": per, "hyp": hyp_text, "ref": ref_text,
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


def _quant(xs: list[float], q: float) -> float:
    if not xs:
        return float("nan")
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


UNIT_STATS = {
    "cer": lambda us: sum(u["ce"] for u in us) / max(1, sum(u["cr"] for u in us)),
    "draft_median": lambda us: _quant([x for u in us for x in u["draft"]], 0.5),
    "draft_p95": lambda us: _quant([x for u in us for x in u["draft"]], 0.95),
    "commit_median": lambda us: _quant([x for u in us for x in u["commit"]], 0.5),
    "share_draft_gt_1_5": lambda us: _share([x for u in us for x in u["draft"]], 1.5),
    "share_draft_gt_2_5": lambda us: _share([x for u in us for x in u["draft"]], 2.5),
    "share_commit_gt_3_0": lambda us: _share([x for u in us for x in u["commit"]], 3.0),
    "rewrite_share": lambda us: sum(u["ret"] for u in us) / sum(u["app"] for u in us) if sum(u["app"] for u in us) else float("nan"),
}


def _share(xs: list[float], limit: float) -> float:
    return sum(1 for x in xs if x > limit) / len(xs) if xs else float("nan")


def pool(rows: list[dict], B: int = 1000) -> dict:
    ce, cr = sum(r["char_edits"] for r in rows), sum(r["char_ref"] for r in rows)
    we, wr = sum(r["word_edits"] for r in rows), sum(r["word_ref"] for r in rows)
    d = [x for r in rows for x in r["draft_lat"]]
    c = [x for r in rows for x in r["commit_lat"]]
    ref_words = sum((r["latency"] or {}).get("reference_words", 0) for r in rows)
    app, ret = sum(r["appeared"] for r in rows), sum(r["retracted"] for r in rows)
    out = {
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
        "per_session": {r["session"]: {"cer": r["cer"], "draft_median": (r["latency"] or {}).get("draft", {}).get("median"),
                                       "rewrite_share": r["rewrite_share"]} for r in rows},
    }
    if all("utts" in r for r in rows):
        blocks = [make_blocks(r["utts"]) for r in rows]
        units = [u for r in rows for u in r["utts"]]
        out["block_bootstrap"] = {
            "note": "95% CI from resampling ~30 s blocks of utterances within each session (stratified by session); "
                    "between-run and between-session variance are not included.",
            "blocks": sum(len(b) for b in blocks),
            **{name: {"estimate": round(f(units), 4), "ci95": [round(x, 4) for x in block_bootstrap(blocks, f, B=B)]}
               for name, f in UNIT_STATS.items()},
        }
        out["utterance_cer_gap"] = round(UNIT_STATS["cer"](units) - (ce / cr if cr else 0), 4)
    return out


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
    ap.add_argument("--minutes", type=float, default=10.0, help="speech audio per set")
    ap.add_argument("--session-min", type=float, default=3.0)
    ap.add_argument("--name", required=True)
    ap.add_argument("--config", action="append", default=[])
    ap.add_argument("--set", action="append", default=[], help="config override section.key=value")
    ap.add_argument("--allow-dirty", action="store_true", help="run from uncommitted code (not reportable)")
    a = ap.parse_args()

    require_clean(a.allow_dirty)
    cfg = C.load(*a.config, sets=a.set)
    run_dir = new_run(f"stream-{a.name}", cfg, {"system": "lahja-streaming", "sets": a.sets, "configs": a.config,
                                                 "minutes_per_set": a.minutes, "session_min": a.session_min,
                                                 "overrides": a.set})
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
