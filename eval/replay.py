"""Replay harness: play recordings into the live pipeline at real-time speed.

The harness takes the dashboard's place (report Section 1.4): it opens the
same audio WebSocket, sends 16 kHz int16 PCM in 100 ms frames, and at the
same time subscribes to the stream's captions like an overlay page. Frame i
(covering audio [0.1 i, 0.1 (i+1)) s) is sent at T0 + 0.1 (i+1), the moment a
live microphone would have finished capturing it, so caption times measured
here include capture framing, network, decoding, cleaning and fan-out, but
not browser rendering.

All event times are seconds since T0 on one monotonic clock (the "capture
clock"), the same clock in which reference word times are expressed.
"""
from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import numpy as np
import soundfile as sf
from websockets.asyncio.client import connect

from eval.metrics import Update
from lahja.config import ROOT

FRAME = 1600  # 100 ms at 16 kHz


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def server(sets: list[str] | None = None, configs: list[str] | None = None, log_path: Path | None = None,
           timeout: float = 180.0):
    """Run `python -m lahja.server` in a subprocess on a free port."""
    port = _free_port()
    cmd = [sys.executable, "-m", "lahja.server", "--set", "server.host=127.0.0.1", "--set", f"server.port={port}"]
    for c in configs or []:
        cmd += ["--config", c]
    for s in sets or []:
        cmd += ["--set", s]
    out = open(log_path, "w") if log_path else subprocess.DEVNULL
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                            env={**os.environ, "PYTHONUNBUFFERED": "1"})
    base = f"http://127.0.0.1:{port}"
    try:
        t0 = time.monotonic()
        while True:
            if proc.poll() is not None:
                raise RuntimeError(f"server exited with code {proc.returncode}; see {log_path}")
            try:
                if httpx.get(base + "/healthz", timeout=1.0).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() - t0 > timeout:
                raise TimeoutError("server did not start")
            time.sleep(0.5)
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        if log_path:
            out.close()


@dataclass
class ReplayResult:
    audio_s: float
    events: list[dict] = field(default_factory=list)      # caption messages with "t"
    control: list[dict] = field(default_factory=list)     # audio-socket replies
    summary: dict = field(default_factory=dict)
    send_lag_max_s: float = 0.0

    def updates(self) -> list[Update]:
        return [Update(e["t"], [w["text"] for w in e["commit"]], [w["text"] for w in e["drafts"]])
                for e in self.events if e.get("type") == "update"]

    def committed_text(self) -> str:
        return " ".join(w["text"] for e in self.events if e.get("type") == "update" for w in e["commit"])


def load_audio(path: Path) -> np.ndarray:
    audio, sr = sf.read(path, dtype="float32")
    if sr != 16000 or audio.ndim != 1:
        raise ValueError(f"{path}: need 16 kHz mono, got {sr} Hz, {audio.ndim} channel(s)")
    return audio


async def replay(base: str, audio: np.ndarray, *, vocabulary: list[str] | None = None,
                 log_name: str | None = None, tail_s: float = 1.0, speed: float = 1.0) -> ReplayResult:
    async with httpx.AsyncClient() as http:
        r = await http.post(base + "/api/streams", params={"ephemeral": "true"})
        r.raise_for_status()
        s = r.json()
    ws_base = base.replace("http://", "ws://")
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    res = ReplayResult(audio_s=len(audio) / 16000)
    t0_box: list[float] = []

    async with connect(f"{ws_base}/ws/captions/{s['token']}", max_size=1 << 22) as cap, \
               connect(f"{ws_base}/ws/audio/{s['stream_id']}?key={s['key']}", max_size=1 << 22) as aud:

        async def read_captions():
            async for raw in cap:
                now = time.monotonic()
                msg = json.loads(raw)
                msg["t"] = now - t0_box[0] if t0_box else None
                res.events.append(msg)

        async def read_control():
            async for raw in aud:
                msg = json.loads(raw)
                msg["t"] = time.monotonic() - t0_box[0] if t0_box else None
                res.control.append(msg)

        cap_task = asyncio.create_task(read_captions())
        ctl_task = asyncio.create_task(read_control())
        if vocabulary:
            await aud.send(json.dumps({"type": "vocabulary", "words": vocabulary}))
        await aud.send(json.dumps({"type": "start", "log": log_name}))
        while not any(m.get("type") == "started" for m in res.control):
            await asyncio.sleep(0.01)
        t0 = time.monotonic()
        t0_box.append(t0)
        for i in range(0, len(pcm), FRAME):
            target = t0 + (i // FRAME + 1) * 0.1 / speed
            delay = target - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            else:
                res.send_lag_max_s = max(res.send_lag_max_s, -delay)
            await aud.send(pcm[i:i + FRAME].tobytes())
        await aud.send(json.dumps({"type": "stop"}))
        deadline = time.monotonic() + 120
        while not any(m.get("type") == "stopped" for m in res.control):
            if time.monotonic() > deadline:
                raise TimeoutError("server did not finish the stream")
            await asyncio.sleep(0.02)
        await asyncio.sleep(tail_s)
        res.summary = next(m for m in res.control if m.get("type") == "stopped")
        cap_task.cancel()
        ctl_task.cancel()
    return res


def main() -> None:
    import argparse

    from eval.metrics import replay_timeline

    ap = argparse.ArgumentParser(description="Replay one WAV file through a fresh server and print the captions.")
    ap.add_argument("wav", type=Path)
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args()
    audio = load_audio(a.wav)
    with server(a.set, log_path=ROOT / "results" / "server_replay.log") as base:
        res = asyncio.run(replay(base, audio))
    tl = replay_timeline(res.updates())
    print("committed:", res.committed_text())
    print(f"updates={len(res.updates())} rewrite_share={tl.rewrite_share:.3f} summary={res.summary} "
          f"send_lag_max={res.send_lag_max_s:.3f}s")


if __name__ == "__main__":
    main()
