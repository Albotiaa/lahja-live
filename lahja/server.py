"""Lahja Live server: audio in, captions out.

    python -m lahja.server [--config configs/experiments/x.yaml] [--set section.key=value ...]

Routes
  GET  /dashboard              streamer dashboard (FR-08)
  GET  /o/{token}              transparent 9:16 overlay for LIVE Studio / OBS (FR-07)
  GET  /guide                  setup guide
  POST /api/streams            create a stream: {stream_id, key, token, overlay_path}
  GET  /api/streams/{id}?key=  restore a stream's settings in the dashboard
  WS   /ws/audio/{id}?key=     16 kHz int16 PCM frames + JSON control (FR-01)
  WS   /ws/captions/{token}    caption, style and clear messages for overlays
  GET  /healthz                backend and engine status

Two secrets per stream: the `key` lets the dashboard send audio and change
settings and never leaves the streamer's browser; the `token` in the overlay
link only lets a page read captions.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
import secrets
import statistics
import time
from collections import deque
from pathlib import Path
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field

import numpy as np
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from lahja import config as C
from lahja.backends.base import Backend, make_backend
from lahja.delivery.cleaner import Cleaner
from lahja.delivery.hub import Hub
from lahja.engine.stream_manager import SR, StreamSession, Update
from lahja.engine.vad import SileroVAD
from lahja.engine.worker import Engine

log = logging.getLogger("lahja.server")
WEB = C.ROOT / "web"
STREAMS_FILE = C.ROOT / "data" / "streams.json"
LIVE_LOGS = C.ROOT / "results" / "live_logs"
PRESETS = {"clean", "boxed", "bold", "highlight"}
POSITIONS = {"upper", "middle", "lower"}
DEFAULT_STYLE = {"preset": "boxed", "size": 1.0, "position": "middle"}


@dataclass
class StreamInfo:
    stream_id: str
    key: str
    token: str
    vocabulary: list[str] = field(default_factory=list)
    style: dict = field(default_factory=lambda: dict(DEFAULT_STYLE))
    mask: bool = False
    created: float = field(default_factory=time.time)


@dataclass
class Live:
    """Runtime state of a stream while its dashboard is connected."""
    session: StreamSession
    cleaner: Cleaner
    enabled: bool = True
    log_file: object | None = None
    delays: deque = field(default_factory=lambda: deque(maxlen=30))
    decode_times: deque = field(default_factory=lambda: deque(maxlen=30))
    errors: int = 0


class App:
    def __init__(self, cfg: dict, backend: Backend | None = None, vad_factory=None,
                 streams_file: Path | None = None):
        self.cfg = cfg
        self.backend = backend
        v = cfg["vad"]
        self.vad_factory = vad_factory or (lambda: SileroVAD(v["threshold"], v["min_silence_ms"], v["speech_pad_ms"]))
        self.hub = Hub()
        self.streams: dict[str, StreamInfo] = {}
        self.by_token: dict[str, str] = {}
        self.live: dict[str, Live] = {}
        self.engine: Engine | None = None
        self.streams_file = streams_file or STREAMS_FILE
        self._ephemeral: set[str] = set()
        self._load_streams()

    # -------------------------------------------------------- persistence
    def _load_streams(self) -> None:
        if self.streams_file.exists():
            for d in json.loads(self.streams_file.read_text(encoding="utf-8")):
                info = StreamInfo(**d)
                self.streams[info.stream_id] = info
                self.by_token[info.token] = info.stream_id

    def _save_streams(self) -> None:
        self.streams_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.streams_file.with_suffix(".tmp")
        keep = [asdict(s) for s in self.streams.values() if s.stream_id not in self._ephemeral]
        tmp.write_text(json.dumps(keep, ensure_ascii=False, indent=1))
        tmp.replace(self.streams_file)

    def create_stream(self, ephemeral: bool = False) -> StreamInfo:
        """`ephemeral` streams (evaluation runs) are not written to disk."""
        info = StreamInfo(secrets.token_hex(4), secrets.token_urlsafe(18), secrets.token_urlsafe(9))
        self.streams[info.stream_id] = info
        self.by_token[info.token] = info.stream_id
        if ephemeral:
            self._ephemeral.add(info.stream_id)
        else:
            self._save_streams()
        return info

    def check_key(self, stream_id: str, key: str | None) -> StreamInfo:
        info = self.streams.get(stream_id)
        if info is None or not key or not secrets.compare_digest(info.key, key):
            raise HTTPException(status_code=403, detail="unknown stream or wrong key")
        return info

    # -------------------------------------------------------- engine callbacks
    async def on_update(self, upd: Update) -> None:
        info, live = self.streams.get(upd.stream_id), self.live.get(upd.stream_id)
        if info is None or live is None:
            return
        stream_now = live.session.samples_in / SR
        live.decode_times.append(upd.decode_s)
        if upd.commit or upd.drafts:
            live.delays.append(stream_now - upd.audio_end_s + upd.decode_s)
        if live.log_file is not None:
            live.log_file.write(json.dumps({
                "seq": upd.seq, "kind": upd.kind, "wall": time.time(), "stream_s": round(stream_now, 3),
                "audio_end_s": round(upd.audio_end_s, 3), "decode_s": round(upd.decode_s, 4),
                "commit": [w.to_dict() for w in upd.commit], "drafts": [w.to_dict() for w in upd.drafts],
            }, ensure_ascii=False) + "\n")
        if not live.enabled:
            return
        commit = [w.to_msg() for w in live.cleaner.clean(upd.commit)]
        drafts = [w.to_msg() for w in live.cleaner.clean(upd.drafts)]
        self.hub.publish(info.token, {
            "type": "update", "seq": upd.seq, "kind": upd.kind, "stream_s": round(stream_now, 3),
            "audio_end_s": round(upd.audio_end_s, 3), "commit": commit, "drafts": drafts,
        })

    async def on_clear(self, stream_id: str) -> None:
        info = self.streams.get(stream_id)
        if info is not None:
            self.hub.publish(info.token, {"type": "clear"})

    async def on_error(self, stream_id: str, message: str) -> None:
        live = self.live.get(stream_id)
        if live is not None:
            live.errors += 1
        info = self.streams.get(stream_id)
        if info is not None:
            self.hub.publish(info.token, {"type": "status", "error": message})

    # -------------------------------------------------------- stream lifecycle
    def start_stream(self, info: StreamInfo, log_name: str | None) -> Live:
        session = StreamSession(info.stream_id, self.cfg, self.vad_factory())
        session.set_vocabulary(info.vocabulary)
        cleaner = Cleaner(self.cfg)
        cleaner.mask = info.mask
        live = Live(session, cleaner)
        if log_name:
            LIVE_LOGS.mkdir(parents=True, exist_ok=True)
            live.log_file = open(LIVE_LOGS / f"{log_name}.jsonl", "w", encoding="utf-8")
        self.live[info.stream_id] = live
        self.engine.add(session)
        return live

    async def stop_stream(self, stream_id: str) -> dict:
        live = self.live.get(stream_id)
        if live is None:
            return {}
        live.session.end_of_stream()
        await self.engine.drain(stream_id)
        self.engine.remove(stream_id)
        self.live.pop(stream_id, None)
        if live.log_file is not None:
            live.log_file.close()
        return {"passes": live.session.passes, "errors": live.errors,
                "dropped": dict(live.cleaner.dropped), "audio_s": round(live.session.samples_in / SR, 3)}

    def status(self, stream_id: str) -> dict:
        info = self.streams.get(stream_id)
        # Pages subscribed to this stream's captions: overlays in LIVE Studio
        # or OBS plus the dashboard's own preview.
        subscribers = self.hub.subscribers(info.token) if info else 0
        live = self.live.get(stream_id)
        if live is None:
            return {"type": "status", "live": False, "subscribers": subscribers}
        s = live.session
        return {
            "type": "status", "live": True, "subscribers": subscribers, "enabled": live.enabled, "in_speech": s.in_utt,
            "vad_prob": round(s.vad.last_prob, 2), "audio_s": round(s.samples_in / SR, 1),
            "median_delay_s": round(statistics.median(live.delays), 2) if live.delays else None,
            "median_decode_s": round(statistics.median(live.decode_times), 2) if live.decode_times else None,
            "errors": live.errors,
        }


def _clean_style(raw: dict, current: dict) -> dict:
    style = dict(current)
    if raw.get("preset") in PRESETS:
        style["preset"] = raw["preset"]
    if raw.get("position") in POSITIONS:
        style["position"] = raw["position"]
    if isinstance(raw.get("size"), (int, float)):
        style["size"] = float(min(1.6, max(0.6, raw["size"])))
    return style


def create_app(cfg: dict, backend: Backend | None = None, vad_factory=None,
               streams_file: Path | None = None) -> FastAPI:
    state = App(cfg, backend, vad_factory, streams_file)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if state.backend is None:
            state.backend = make_backend(cfg)
            state.backend.warmup()
        state.engine = Engine(state.backend, state.on_update, state.on_clear, state.on_error)
        state.engine.start()
        yield
        await state.engine.stop()

    app = FastAPI(title="Lahja Live", lifespan=lifespan)
    app.state.lahja = state
    app.mount("/static", StaticFiles(directory=WEB), name="static")

    @app.get("/")
    async def root():
        return RedirectResponse("/dashboard")

    @app.get("/dashboard")
    async def dashboard():
        return FileResponse(WEB / "dashboard" / "index.html")

    @app.get("/guide")
    async def guide():
        return FileResponse(WEB / "guides" / "index.html")

    @app.get("/o/{token}")
    async def overlay(token: str):
        if token not in state.by_token:
            raise HTTPException(status_code=404, detail="unknown overlay link")
        return FileResponse(WEB / "overlay" / "index.html")

    @app.post("/api/streams")
    async def create_stream(ephemeral: bool = False):
        info = state.create_stream(ephemeral)
        return {"stream_id": info.stream_id, "key": info.key, "token": info.token,
                "overlay_path": f"/o/{info.token}", "style": info.style, "vocabulary": info.vocabulary}

    @app.get("/api/streams/{stream_id}")
    async def get_stream(stream_id: str, key: str | None = None):
        info = state.check_key(stream_id, key)
        return {"stream_id": info.stream_id, "token": info.token, "overlay_path": f"/o/{info.token}",
                "style": info.style, "vocabulary": info.vocabulary, "mask": info.mask}

    @app.post("/api/metrics/style")
    async def style_metric(request: Request):
        """PR-07: the overlay reports when it applied a style change. Both
        times come from the same browser clock (dashboard and overlay run on
        the streamer's machine)."""
        try:
            d = await request.json()
            token, sent, applied = d["token"], float(d["sent_ms"]), float(d["applied_ms"])
        except (ValueError, KeyError, TypeError):
            raise HTTPException(status_code=400, detail="bad style metric")
        if token not in state.by_token:
            raise HTTPException(status_code=404)
        LIVE_LOGS.mkdir(parents=True, exist_ok=True)
        with open(LIVE_LOGS / "style_latency.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"stream_id": state.by_token[token], "sent_ms": sent, "applied_ms": applied,
                                "latency_ms": applied - sent}) + "\n")
        return {"ok": True}

    @app.get("/healthz")
    async def healthz():
        return {"ok": True, "backend": state.backend.name if state.backend else None,
                "engine": state.engine.stats if state.engine else None,
                "live_streams": len(state.live), "hub_dropped": state.hub.dropped_messages}

    @app.websocket("/ws/captions/{token}")
    async def captions(ws: WebSocket, token: str):
        if token not in state.by_token:
            await ws.close(code=4404)
            return
        await ws.accept()
        info = state.streams[state.by_token[token]]
        await ws.send_json({"type": "style", **info.style})   # current style first
        q = state.hub.subscribe(token)

        async def pump():
            while True:
                await ws.send_json(await q.get())

        async def watch():
            # Overlays never send anything; receive() returns when the page closes,
            # so a closed page stops counting as a subscriber at once.
            while (await ws.receive())["type"] != "websocket.disconnect":
                pass

        tasks = [asyncio.create_task(pump()), asyncio.create_task(watch())]
        try:
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                t.cancel()
            for t in done:
                exc = t.exception()
                if exc is not None and not isinstance(exc, (WebSocketDisconnect, RuntimeError)):
                    log.warning("caption socket for %s… ended with %r", token[:4], exc)
        finally:
            for t in tasks:
                t.cancel()
            state.hub.unsubscribe(token, q)

    @app.websocket("/ws/audio/{stream_id}")
    async def audio(ws: WebSocket, stream_id: str, key: str | None = None):
        try:
            info = state.check_key(stream_id, key)
        except HTTPException:
            await ws.close(code=4403)
            return
        await ws.accept()
        if stream_id in state.live:   # a reloaded dashboard replaces the old session
            await state.stop_stream(stream_id)
        async def send_status():
            while True:
                await ws.send_json(state.status(stream_id))
                await asyncio.sleep(1.0)

        status_task = asyncio.create_task(send_status())

        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes") is not None:
                    live = state.live.get(stream_id)
                    if live is not None:
                        pcm = np.frombuffer(msg["bytes"], dtype="<i2").astype(np.float32) / 32768.0
                        live.session.push(pcm)
                    continue
                ctl = json.loads(msg.get("text") or "{}")
                kind = ctl.get("type")
                if kind == "start":
                    name = ctl.get("log")
                    name = name if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", name) else None
                    if stream_id in state.live:
                        await state.stop_stream(stream_id)
                    state.start_stream(info, name)
                    await ws.send_json({"type": "started", "prompt": state.live[stream_id].session.prompt})
                elif kind == "stop":
                    summary = await state.stop_stream(stream_id)
                    await ws.send_json({"type": "stopped", **summary})
                elif kind == "vocabulary":
                    words = [str(w)[:60] for w in ctl.get("words", []) if str(w).strip()][:200]
                    info.vocabulary = words
                    state._save_streams()
                    live = state.live.get(stream_id)
                    if live is not None:
                        live.session.set_vocabulary(words)
                    await ws.send_json({"type": "vocabulary", "words": words,
                                        "prompt": live.session.prompt if live else None})
                elif kind == "style":
                    info.style = _clean_style(ctl, info.style)
                    state._save_streams()
                    state.hub.publish(info.token, {"type": "style", **info.style, "sent_ms": ctl.get("sent_ms")})
                    await ws.send_json({"type": "style_ack", **info.style})
                elif kind == "mask":
                    info.mask = bool(ctl.get("on"))
                    state._save_streams()
                    live = state.live.get(stream_id)
                    if live is not None:
                        live.cleaner.mask = info.mask
                    await ws.send_json({"type": "mask", "on": info.mask})
                elif kind == "captions":
                    live = state.live.get(stream_id)
                    if live is not None:
                        live.enabled = bool(ctl.get("on", True))
                        if not live.enabled:
                            state.hub.publish(info.token, {"type": "clear"})
                    await ws.send_json({"type": "captions", "on": bool(live and live.enabled)})
        except WebSocketDisconnect:
            pass
        finally:
            status_task.cancel()
            if stream_id in state.live:
                await state.stop_stream(stream_id)

    return app


def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--config", action="append", default=[])
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    cfg = C.load(*a.config, sets=a.set)
    uvicorn.run(create_app(cfg), host=cfg["server"]["host"], port=int(cfg["server"]["port"]),
                log_level="info", ws_max_size=1 << 20)


if __name__ == "__main__":
    main()
