"""System 4 of the comparison: Deepgram Nova-3 streaming on the same sessions.

The harness streams each session's audio to Deepgram's live endpoint at real
time, in the same 100 ms frames and on the same capture clock as
eval/replay.py. Interim results are treated as drafts and final results as
committed words, then the session is scored with exactly the same code as the
Lahja Live pipeline (eval/stream_eval.score_session): same normalisation, same
reference word times, same latency and stability definitions. No cleaner is
applied to Deepgram output.

Language codes (Deepgram models-and-languages overview): ar-SA (Saudi/Gulf),
ar-AE (Emirati), ar-EG (Egyptian), ar (MSA).

The API key is read from the environment variable DEEPGRAM_API_KEY or from a
git-ignored .env file in the project root; it is never written to run logs.

    python -m eval.deepgram_eval --sets egy_casablanca --minutes 10
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from urllib.parse import urlencode

import numpy as np
from websockets.asyncio.client import connect

from eval.replay import FRAME, ReplayResult, load_audio
from eval.runs import finish, new_run, require_clean
from eval.sessions import build_sessions
from eval.stream_eval import pool, score_session
from lahja import config as C

DIALECT = {"gulf_sada22": "ar-SA", "gulf_casablanca_uae": "ar-AE", "egy_casablanca": "ar-EG",
           "msa_fleurs": "ar", "cs_mixat_tri": "ar-AE",
           "gulf_sada22_dev": "ar-SA", "egy_casablanca_dev": "ar-EG", "msa_fleurs_dev": "ar"}


def language_for(set_id: str, mode: str) -> str:
    """mode 'ar': one generic Arabic code for every set (like Lahja Live, which
    has no dialect selector); 'dialect': the set's dialect code (information
    Lahja Live is not given); 'multi': Nova-3 multilingual code-switching."""
    if mode == "ar":
        return "ar"
    if mode == "multi":
        return "multi"
    return DIALECT[set_id]
ENDPOINT = "wss://api.deepgram.com/v1/listen"


def api_key() -> str:
    key = os.environ.get("DEEPGRAM_API_KEY")
    env = C.ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("DEEPGRAM_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"')
    if not key:
        raise SystemExit("Set DEEPGRAM_API_KEY (environment or .env) to run the Deepgram comparison.")
    return key


async def stream_session(audio: np.ndarray, language: str, key: str) -> ReplayResult:
    params = {"model": "nova-3", "language": language, "encoding": "linear16", "sample_rate": 16000,
              "channels": 1, "interim_results": "true", "punctuate": "true", "smart_format": "false",
              "endpointing": 300}
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    res = ReplayResult(audio_s=len(audio) / 16000)
    t0_box: list[float] = []
    async with connect(f"{ENDPOINT}?{urlencode(params)}", additional_headers={"Authorization": f"Token {key}"},
                       max_size=1 << 22) as ws:
        t_ping = time.monotonic()
        await (await ws.ping())
        rtt_ms = round((time.monotonic() - t_ping) * 1000, 1)   # network round trip from the test machine

        async def reader():
            async for raw in ws:
                now = time.monotonic()
                msg = json.loads(raw)
                if msg.get("type") != "Results":
                    res.control.append({"t": now - t0_box[0] if t0_box else None, **{k: msg.get(k) for k in ("type", "error", "description")}})
                    continue
                alt = (msg.get("channel", {}).get("alternatives") or [{}])[0]
                words = [{"text": w.get("punctuated_word") or w["word"], "start": w.get("start"), "end": w.get("end"),
                          "prob": w.get("confidence")} for w in alt.get("words", [])]
                ev = {"type": "update", "t": now - t0_box[0], "deepgram_final": msg.get("is_final")}
                if msg.get("is_final"):
                    ev.update(commit=words, drafts=[])
                else:
                    ev.update(commit=[], drafts=words)
                res.events.append(ev)

        rd = asyncio.create_task(reader())
        t0 = time.monotonic()
        t0_box.append(t0)
        for i in range(0, len(pcm), FRAME):
            delay = t0 + (i // FRAME + 1) * 0.1 - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            else:
                res.send_lag_max_s = max(res.send_lag_max_s, -delay)
            await ws.send(pcm[i:i + FRAME].tobytes())
        await ws.send(json.dumps({"type": "CloseStream"}))
        try:
            await asyncio.wait_for(rd, timeout=30)
        except asyncio.TimeoutError:
            rd.cancel()
            res.control.append({"type": "timeout", "error": "no close after CloseStream within 30 s"})
    res.summary = {"stopped": True, "passes": len(res.events), "errors": sum(1 for c in res.control if c.get("error")),
                   "rtt_ms": rtt_ms,
                   "decode_failures": 0, "dropped_finals": 0, "undecoded_finals": 0, "no_speech_skips": 0, "dropped": {}}
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sets", nargs="+", required=True)
    ap.add_argument("--minutes", type=float, default=10.0)
    ap.add_argument("--session-min", type=float, default=3.0)
    ap.add_argument("--language-mode", choices=["ar", "dialect", "multi"], default="ar")
    ap.add_argument("--name", default=None,
                    help="run name suffix (default: the language mode); dev checks use dev-<mode>, smoke tests smoke")
    ap.add_argument("--allow-dirty", action="store_true", help="run from uncommitted code (not reportable)")
    a = ap.parse_args()
    require_clean(a.allow_dirty)
    key = api_key()
    cfg = {"system": "deepgram-nova-3", "endpoint": ENDPOINT, "language_mode": a.language_mode,
           "languages": {s: language_for(s, a.language_mode) for s in a.sets},
           "interim_results": True, "endpointing_ms": 300}
    run_dir = new_run(f"deepgram-{a.name or a.language_mode}", cfg, {"system": "deepgram nova-3 streaming", "sets": a.sets, "minutes_per_set": a.minutes})
    metrics, all_rows = {"system": "deepgram-nova-3", "sets": {}}, []
    for set_id in a.sets:
        rows = []
        for sp in build_sessions(set_id, a.minutes, a.session_min):
            sess = json.loads(sp.read_text(encoding="utf-8"))
            res = asyncio.run(stream_session(load_audio(C.ROOT / sess["audio"]), language_for(set_id, a.language_mode), key))
            row = score_session(sess, res)
            row["set"] = set_id
            rows.append(row)
            with open(run_dir / f"events-{sess['session']}.jsonl", "w", encoding="utf-8") as f:
                for e in res.events + res.control:
                    f.write(json.dumps(e, ensure_ascii=False) + "\n")
            print(f"  {sess['session']}: CER {row['cer']:.3f} rewrite {row['rewrite_share']:.3f}", flush=True)
        metrics["sets"][set_id] = pool(rows)
        all_rows += rows
        print(f"{set_id}: {metrics['sets'][set_id]}", flush=True)
    with open(run_dir / "sessions.jsonl", "w", encoding="utf-8") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    metrics["all"] = pool(all_rows)
    finish(run_dir, metrics)
    print("->", run_dir.relative_to(C.ROOT))


if __name__ == "__main__":
    main()
