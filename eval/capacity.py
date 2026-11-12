"""Concurrent streams on one machine (PR-06).

For N = 1, 2, ... the harness replays N different sessions into one server at
the same time (real time, separate streams) and pools draft/commit latency,
CER and decoding passes per stream-minute. The capacity is the largest N
whose pooled median draft latency still meets PR-01 (1.5 s) and 95th
percentile meets 2.5 s. PR-06 is defined on an NVIDIA L4; Mac results are
reported as Mac results only.

    python -m eval.capacity --set-id egy_casablanca --max-n 4 --minutes 3
"""
from __future__ import annotations

import argparse
import asyncio
import json

from eval.replay import load_audio, replay, server
from eval.runs import finish, new_run, require_clean
from eval.sessions import build_sessions
from eval.stream_eval import pool, score_session
from lahja import config as C


async def run_n(base: str, sessions: list[dict]) -> list:
    audios = [load_audio(C.ROOT / s["audio"]) for s in sessions]
    return await asyncio.gather(*(replay(base, a) for a in audios))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set-id", default="egy_casablanca")
    ap.add_argument("--max-n", type=int, default=4)
    ap.add_argument("--minutes", type=float, default=3.0, help="length of each concurrent session")
    ap.add_argument("--config", action="append", default=[])
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--name", default="capacity", help="run name (capacity-full for the full queue)")
    ap.add_argument("--allow-dirty", action="store_true", help="run from uncommitted code (not reportable)")
    a = ap.parse_args()

    require_clean(a.allow_dirty)
    cfg = C.load(*a.config, sets=a.set)
    run_dir = new_run(a.name, cfg, {"system": "lahja-streaming", "set": a.set_id, "max_n": a.max_n, "overrides": a.set})
    paths = build_sessions(a.set_id, a.minutes * a.max_n, session_min=a.minutes)
    sessions = [json.loads(p.read_text(encoding="utf-8")) for p in paths][: a.max_n]
    results = {}
    with server(a.set, a.config, log_path=run_dir / "server.log") as base:
        for n in range(1, len(sessions) + 1):
            res = asyncio.run(run_n(base, sessions[:n]))
            rows = [score_session(s, r) for s, r in zip(sessions[:n], res)]
            p = pool(rows)
            stream_min = sum(r["audio_s"] for r in rows) / 60
            p["passes_per_stream_min"] = round(p["passes"] / stream_min, 2) if stream_min else None
            d = p["draft_latency_s"]
            p["meets_pr01"] = bool(d["median"] is not None and d["median"] <= 1.5 and d["p95"] <= 2.5)
            results[str(n)] = p
            print(f"N={n}: draft {d} commit {p['commit_latency_s']} CER {p['cer']} "
                  f"passes/stream-min {p['passes_per_stream_min']} lag {p['send_lag_max_s']} meets PR-01: {p['meets_pr01']}", flush=True)
    capacity = max((int(n) for n, p in results.items() if p["meets_pr01"]), default=0)
    finish(run_dir, {"set": a.set_id, "by_n": results, "capacity_meeting_pr01": capacity})
    print(f"capacity meeting PR-01: {capacity} -> {run_dir.relative_to(C.ROOT)}")


if __name__ == "__main__":
    main()
