"""Rescore a finished streaming run from its stored caption events.

Sessions are deterministic (same manifest, seed, length), so after reference
word times become available (e.g. dev sets aligned later) a run can be scored
again without replaying audio: the caption events with their capture-clock
times are in events-<session>.jsonl and the integrity counts in
sessions.jsonl. Writes metrics_rescored.json next to the original metrics,
which are left untouched.

    python -m eval.rescore results/runs/<run_id>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval.replay import ReplayResult
from eval.sessions import build_sessions
from eval.stream_eval import pool, score_session
from lahja.config import ROOT


def rescore(run_dir: Path) -> dict:
    meta = json.loads((run_dir / "run.json").read_text())
    old = {r["session"]: r for r in (json.loads(l) for l in (run_dir / "sessions.jsonl").read_text(encoding="utf-8").splitlines())}
    out = {"rescored_from": run_dir.name, "sets": {}}
    for set_id in meta["sets"]:
        paths = build_sessions(set_id, meta["minutes_per_set"], meta.get("session_min", 3.0), require_alignment=True)
        rows = []
        for sp in paths:
            sess = json.loads(sp.read_text(encoding="utf-8"))
            prev = old[sess["session"]]
            if abs(prev["audio_s"] - sess["duration"]) > 0.01:
                raise ValueError(f"{sess['session']}: rebuilt session differs from the replayed one")
            events = [json.loads(l) for l in (run_dir / f"events-{sess['session']}.jsonl").read_text(encoding="utf-8").splitlines()]
            res = ReplayResult(audio_s=sess["duration"], events=events, send_lag_max_s=prev["send_lag_max_s"],
                               hub_dropped=prev["hub_dropped"])
            res.summary = {"stopped": True, "passes": prev["passes"], "dropped": prev["dropped"],
                           **{k: prev[k] for k in ("errors", "decode_failures", "dropped_finals", "undecoded_finals",
                                                   "no_speech_skips")}}
            row = score_session(sess, res)
            row["set"] = set_id
            rows.append(row)
        out["sets"][set_id] = pool(rows)
    (run_dir / "metrics_rescored.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=Path)
    a = ap.parse_args()
    for r in a.runs:
        m = rescore(r)
        for s, v in m["sets"].items():
            bb = v.get("block_bootstrap", {})
            print(f"{r.name} {s}: CER {v['cer']} draft median {v['draft_latency_s']['median']} "
                  f"p95 {v['draft_latency_s']['p95']} commit median {v['commit_latency_s']['median']} "
                  f"rewrite {v['rewrite_share']} matched {v['matched_share']}")


if __name__ == "__main__":
    main()
