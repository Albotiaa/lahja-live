"""Lahja Live server: audio in, captions out.

    python -m lahja.server [--config configs/experiments/x.yaml] [--set section.key=value ...]

Routes
  GET  /dashboard              streamer dashboard (FR-08)
  GET  /o/{token}              transparent 9:16 overlay for LIVE Studio / OBS (FR-07)
  GET  /guide                  setup guide
  POST /api/streams            create a stream: {stream_id, key, token, overlay_path}
  GET  /api/streams/{id}       restore a stream's settings (header: Authorization: Bearer <key>)
  WS   /ws/audio/{id}          first message {"type":"auth","key":...}; then 16 kHz int16 PCM
                               frames of 100 ms and JSON control messages (FR-01)
  WS   /ws/captions/{token}    caption, style and clear messages for overlays
  POST /api/metrics/style      overlay reports when it applied a style change (PR-07)
  GET  /healthz                liveness (details only when server.allow_eval is on)

Two secrets per stream: the `key` lets the dashboard send audio and change
settings, is never put in a URL, and never leaves the streamer's browser; the
`token` in the overlay link only lets a page read captions.

Limits that keep one client from starving the rest (docs/ISSUES.md I-11):
fixed 100 ms audio frames, audio no faster than real time, a cap on live
streams and on overlays per stream, a cap on queued utterances per stream.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import re
import secrets
import statistics
import time
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from fastapi import FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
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
FRAME_BYTES = 3200            # 100 ms of 16 kHz int16 mono
AUTH_TIMEOUT_S = 5.0
LOG_NAME = re.compile(r"[A-Za-z0-9_.-]{1,100}")


class RedactKeys(logging.Filter):
    """Defence in depth: never let a stream key reach a log line."""
    pattern = re.compile(r"(key=)[^&\s\"']+")

    def filter(self, record: logging.LogRecord) -> bool:
        if record.args:
            record.args = tuple(self.pattern.sub(r"\1[redacted]", a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str):
            record.msg = self.pattern.sub(r"\1[redacted]", record.msg)
        return True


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
    started_wall: float = field(default_factory=time.monotonic)
    enabled: bool = True
    log_file: object | None = None
    delays: deque = field(default_factory=lambda: deque(maxlen=30))
    decode_times: deque = field(default_factory=lambda: deque(maxlen=30))
    errors: int = 0
    last_error: str | None = None
    last_error_at: float = 0.0


class App:
    def __init__(self, cfg: dict, backend: Backend | None = None, vad_factory=None,
                 streams_file: Path | None = None):
        self.cfg = cfg
        self.srv = cfg["server"]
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
        self._style_sent: dict[str, set[float]] = {}   # sent_ms values actually published, per token
        self.owner: dict[str, WebSocket] = {}           # audio socket that owns each live session
        Cleaner(cfg)                                   # fail at startup if a cleaner list is missing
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
        """`ephemeral` streams (evaluation runs only) are not written to disk."""
        while True:
            sid, token = secrets.token_hex(8), secrets.token_urlsafe(12)
            if sid not in self.streams and token not in self.by_token:
                break
        info = StreamInfo(sid, secrets.token_urlsafe(24), token)
        self.streams[sid] = info
        self.by_token[token] = sid
        if ephemeral:
            self._ephemeral.add(sid)
        else:
            self._save_streams()
        return info

    def check_key(self, stream_id: str, key: str | None) -> StreamInfo:
        info = self.streams.get(stream_id)
        if info is None or not key or not secrets.compare_digest(info.key, key):
            raise HTTPException(status_code=403, detail="unknown stream or wrong key")
        return info

    def update_info(self, info: StreamInfo, **changes) -> None:
        """Persist first, then change memory, so a failed save never looks saved."""
        candidate = StreamInfo(**{**asdict(info), **changes})
        self.streams[info.stream_id] = candidate
        try:
            if info.stream_id not in self._ephemeral:
                self._save_streams()
        except OSError:
            self.streams[info.stream_id] = info
            raise
        for k, v in changes.items():
            setattr(info, k, v)
        self.streams[info.stream_id] = info

    # -------------------------------------------------------- engine callbacks
    async def on_update(self, upd: Update) -> None:
        info, live = self.streams.get(upd.stream_id), self.live.get(upd.stream_id)
        if info is None or live is None or live.session.stream_id != upd.stream_id:
            return
        stream_now = live.session.samples_in / SR
        live.decode_times.append(upd.decode_s)
        if upd.commit or upd.drafts:
            # stream_now already includes the decode time (audio kept arriving).
            live.delays.append(stream_now - upd.audio_end_s)
        if live.log_file is not None:
            live.log_file.write(json.dumps({
                "seq": upd.seq, "kind": upd.kind, "wall": time.time(), "stream_s": round(stream_now, 3),
                "audio_end_s": round(upd.audio_end_s, 3), "decode_s": round(upd.decode_s, 4),
                "no_speech_skip": upd.no_speech_skip,
                "commit": [w.to_dict() for w in upd.commit], "drafts": [w.to_dict() for w in upd.drafts],
            }, ensure_ascii=False) + "\n")
        if not live.enabled:
            return
        c, d = live.cleaner.clean_update(upd.commit, upd.drafts, final=upd.kind == "final")
        commit, drafts = [w.to_msg() for w in c], [w.to_msg() for w in d]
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
            live.last_error = message[:300]
            live.last_error_at = time.time()
        info = self.streams.get(stream_id)
        if info is not None:
            # Overlays (semi-public) get a code only; details go to the dashboard via status().
            self.hub.publish(info.token, {"type": "status", "error": "caption_error"})

    # -------------------------------------------------------- stream lifecycle
    def start_stream(self, info: StreamInfo, log_name: str | None) -> Live:
        if len(self.live) >= int(self.srv["max_live_streams"]):
            raise RuntimeError("server is at its live stream limit")
        if self.engine is None or not self.engine.healthy:
            raise RuntimeError("caption engine is not running")
        session = StreamSession(info.stream_id, self.cfg, self.vad_factory())
        session.set_vocabulary(info.vocabulary)
        cleaner = Cleaner(self.cfg)
        cleaner.mask = info.mask
        live = Live(session, cleaner)
        if log_name and self.srv.get("allow_eval"):
            LIVE_LOGS.mkdir(parents=True, exist_ok=True)
            live.log_file = open(LIVE_LOGS / f"{log_name}.jsonl", "x", encoding="utf-8")
        self.live[info.stream_id] = live
        self.engine.add(session)
        return live

    async def stop_stream(self, stream_id: str, live: Live | None = None) -> dict:
        """Stop `live` (default: the current session). A stale caller never
        stops a session that has since replaced its own."""
        current = self.live.get(stream_id)
        live = live or current
        if live is None:
            return {"stopped": False}
        live.session.end_of_stream()
        undecoded = await self.engine.drain(live.session) if self.engine else len(live.session.finals)
        self.engine.remove(stream_id, live.session)
        if current is live:
            self.live.pop(stream_id, None)
        if live.log_file is not None:
            live.log_file.close()
        s = live.session
        return {"stopped": True, "passes": s.passes, "errors": live.errors, "decode_failures": s.decode_failures,
                "dropped_finals": s.dropped_finals, "undecoded_finals": undecoded, "no_speech_skips": s.no_speech_skips,
                "dropped": dict(live.cleaner.dropped), "audio_s": round(s.samples_in / SR, 3)}

    def status(self, stream_id: str) -> dict:
        info = self.streams.get(stream_id)
        # Pages subscribed to this stream's captions: overlays in LIVE Studio
        # or OBS plus the dashboard's own preview.
        out = {"type": "status", "subscribers": self.hub.subscribers(info.token) if info else 0,
               "engine_ok": bool(self.engine and self.engine.healthy)}
        live = self.live.get(stream_id)
        if live is None:
            return {**out, "live": False}
        s = live.session
        recent_error = live.last_error if time.time() - live.last_error_at < 30 else None
        return {
            **out, "live": True, "enabled": live.enabled, "in_speech": s.in_utt,
            "vad_prob": round(s.vad.last_prob, 2), "audio_s": round(s.samples_in / SR, 1),
            "median_delay_s": round(statistics.median(live.delays), 2) if live.delays else None,
            "median_decode_s": round(statistics.median(live.decode_times), 2) if live.decode_times else None,
            "errors": live.errors, "recent_error": recent_error, "dropped_finals": s.dropped_finals,
        }


def _clean_style(raw: dict, current: dict) -> dict:
    style = dict(current)
    if raw.get("preset") in PRESETS:
        style["preset"] = raw["preset"]
    if raw.get("position") in POSITIONS:
        style["position"] = raw["position"]
    size = raw.get("size")
    if isinstance(size, (int, float)) and math.isfinite(size):
        style["size"] = float(min(1.6, max(0.6, size)))
    return style


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def create_app(cfg: dict, backend: Backend | None = None, vad_factory=None,
               streams_file: Path | None = None) -> FastAPI:
    state = App(cfg, backend, vad_factory, streams_file)
    srv = cfg["server"]
    eval_mode = bool(srv.get("allow_eval"))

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
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(srv.get("allowed_hosts") or ["127.0.0.1", "localhost"]))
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
        info = state.create_stream(ephemeral and eval_mode)
        return {"stream_id": info.stream_id, "key": info.key, "token": info.token,
                "overlay_path": f"/o/{info.token}", "style": info.style, "vocabulary": info.vocabulary}

    @app.get("/api/streams/{stream_id}")
    async def get_stream(stream_id: str, authorization: str | None = Header(default=None)):
        info = state.check_key(stream_id, _bearer(authorization))
        return {"stream_id": info.stream_id, "token": info.token, "overlay_path": f"/o/{info.token}",
                "style": info.style, "vocabulary": info.vocabulary, "mask": info.mask}

    @app.post("/api/metrics/style")
    async def style_metric(request: Request):
        """PR-07: the overlay reports when it applied a style change. Both
        times come from the same browser clock. Only samples for a style the
        server actually published, and no older than 10 s, are kept."""
        if int(request.headers.get("content-length") or 0) > 1024:
            raise HTTPException(status_code=413)
        body = await request.body()
        if len(body) > 1024:
            raise HTTPException(status_code=413)
        try:
            d = json.loads(body)
            token, sent, applied = str(d["token"]), float(d["sent_ms"]), float(d["applied_ms"])
        except (ValueError, KeyError, TypeError):
            raise HTTPException(status_code=400, detail="bad style metric")
        latency = applied - sent
        published = state._style_sent.get(token, set())
        if token not in state.by_token or sent not in published or not (0 <= latency <= 10_000):
            return JSONResponse({"ok": False, "kept": False}, status_code=202)
        published.discard(sent)   # one sample per published change
        LIVE_LOGS.mkdir(parents=True, exist_ok=True)
        with open(LIVE_LOGS / "style_latency.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"stream_id": state.by_token[token], "sent_ms": sent, "applied_ms": applied,
                                "latency_ms": latency}) + "\n")
        return {"ok": True, "kept": True}

    @app.get("/healthz")
    async def healthz():
        ok = bool(state.engine and state.engine.healthy)
        body = {"ok": ok}
        if eval_mode:
            body |= {"backend": state.backend.name if state.backend else None,
                     "engine": state.engine.stats if state.engine else None,
                     "fatal": repr(state.engine.fatal) if state.engine and state.engine.fatal else None,
                     "live_streams": len(state.live), "hub_dropped": state.hub.dropped_messages}
        return JSONResponse(body, status_code=200 if ok else 503)

    @app.websocket("/ws/captions/{token}")
    async def captions(ws: WebSocket, token: str):
        if token not in state.by_token:
            await ws.close(code=4404)
            return
        if state.hub.subscribers(token) >= int(srv["max_overlays_per_stream"]):
            await ws.close(code=4429)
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
            for t in done:
                exc = t.exception()
                if exc is not None and not isinstance(exc, WebSocketDisconnect):
                    log.info("caption socket for %s… closed: %r", token[:4], exc)
        finally:
            for t in tasks:
                t.cancel()
            state.hub.unsubscribe(token, q)

    @app.websocket("/ws/audio/{stream_id}")
    async def audio(ws: WebSocket, stream_id: str):
        await ws.accept()
        # Authenticate with the first message, never with the URL (URLs get logged).
        try:
            first = json.loads(await asyncio.wait_for(ws.receive_text(), AUTH_TIMEOUT_S))
            info = state.check_key(stream_id, first.get("key") if first.get("type") == "auth" else None)
        except (asyncio.TimeoutError, ValueError, AttributeError, HTTPException, WebSocketDisconnect):
            try:
                await ws.close(code=4403)
            except RuntimeError:
                pass
            return
        await ws.send_json({"type": "authed"})
        my_live: Live | None = None   # the session this socket started; only it may stop it

        async def send_status():
            while True:
                await ws.send_json(state.status(stream_id))
                await asyncio.sleep(1.0)

        def status_done(t: asyncio.Task) -> None:
            if not t.cancelled() and t.exception() is not None and not isinstance(t.exception(), WebSocketDisconnect):
                log.warning("status updates stopped for stream %s: %r", stream_id, t.exception())

        status_task = asyncio.create_task(send_status())
        status_task.add_done_callback(status_done)

        async def reply_error(kind: str, message: str) -> None:
            await ws.send_json({"type": "error", "for": kind, "message": message})

        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                data = msg.get("bytes")
                if data is not None:
                    live = state.live.get(stream_id)
                    if live is None or live is not my_live:
                        await reply_error("audio", "no live session for this connection; send start first")
                        continue
                    if len(data) != FRAME_BYTES:
                        await reply_error("audio", f"frames must be {FRAME_BYTES} bytes (100 ms of 16 kHz int16)")
                        await ws.close(code=4400)
                        break
                    elapsed = time.monotonic() - live.started_wall
                    if live.session.samples_in / SR > elapsed + float(srv["pace_slack_s"]):
                        await reply_error("audio", "audio arriving faster than real time")
                        await ws.close(code=4408)
                        break
                    live.session.push(np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0)
                    continue
                try:
                    ctl = json.loads(msg.get("text") or "{}")
                    if not isinstance(ctl, dict):
                        raise ValueError("control message must be a JSON object")
                    kind = ctl.get("type")
                    if kind == "start":
                        name = ctl.get("log")
                        name = name if isinstance(name, str) and LOG_NAME.fullmatch(name) else None
                        current = state.live.get(stream_id)
                        if current is not None:
                            await state.stop_stream(stream_id, current)   # a newer start replaces the old session
                            old = state.owner.get(stream_id)
                            if old is not None and old is not ws:
                                try:   # tell the other tab why its captions stopped
                                    await old.send_json({"type": "replaced"})
                                    await old.close(code=4409)
                                except (RuntimeError, WebSocketDisconnect):
                                    pass
                        my_live = state.start_stream(info, name)
                        state.owner[stream_id] = ws
                        await ws.send_json({"type": "started", "prompt": my_live.session.prompt})
                    elif kind == "stop":
                        summary = await state.stop_stream(stream_id, my_live) if my_live else {"stopped": False}
                        my_live = None
                        await ws.send_json({"type": "stopped", **summary})
                    elif kind == "vocabulary":
                        words = [str(w)[:60] for w in ctl.get("words", []) if str(w).strip()][:200]
                        state.update_info(info, vocabulary=words)
                        live = state.live.get(stream_id)
                        if live is not None:
                            live.session.set_vocabulary(words)
                        await ws.send_json({"type": "vocabulary", "words": words,
                                            "prompt": live.session.prompt if live else None})
                    elif kind == "style":
                        state.update_info(info, style=_clean_style(ctl, info.style))
                        sent = ctl.get("sent_ms")
                        msg_out = {"type": "style", **info.style}
                        if isinstance(sent, (int, float)) and math.isfinite(sent):
                            sent = float(sent)
                            pub = state._style_sent.setdefault(info.token, set())
                            pub.add(sent)
                            while len(pub) > 50:
                                pub.discard(min(pub))
                            msg_out["sent_ms"] = sent   # live message only; the hub stores it without
                        state.hub.publish(info.token, msg_out)
                        await ws.send_json({"type": "style_ack", **info.style})
                    elif kind == "mask":
                        state.update_info(info, mask=bool(ctl.get("on")))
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
                    else:
                        await reply_error(str(kind), "unknown control message")
                except (ValueError, TypeError, AttributeError, KeyError) as exc:
                    await reply_error("control", f"bad control message: {exc}")
                except OSError as exc:
                    log.exception("saving settings for stream %s failed", stream_id)
                    await reply_error("control", f"could not save settings: {exc.strerror or exc}")
                except RuntimeError as exc:
                    await reply_error("start", str(exc))
        except WebSocketDisconnect:
            pass
        finally:
            status_task.cancel()
            if my_live is not None:
                await state.stop_stream(stream_id, my_live)
            if state.owner.get(stream_id) is ws:
                state.owner.pop(stream_id, None)

    return app


def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--config", action="append", default=[])
    ap.add_argument("--set", action="append", default=[])
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    for name in ("uvicorn.access", "uvicorn.error", "lahja"):
        logging.getLogger(name).addFilter(RedactKeys())
    cfg = C.load(*a.config, sets=a.set)
    uvicorn.run(create_app(cfg), host=cfg["server"]["host"], port=int(cfg["server"]["port"]),
                log_level="info", ws_max_size=1 << 16)


if __name__ == "__main__":
    main()
