"""End-to-end through the FastAPI app with a fake backend and VAD: audio in
over the audio socket, captions out over the caption socket."""
import copy
import json
import logging
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from lahja import config as C
from lahja.server import RedactKeys, create_app
from tests.fakes import FakeBackend, FakeVAD, silence, tone


def app(tmp_path, backend=None, **server):
    cfg = copy.deepcopy(C.load())
    cfg["streaming"]["interval_s"] = 0.05
    cfg["server"].update({"allowed_hosts": ["testserver"], "allow_eval": True, "pace_slack_s": 1000.0, **server})
    return create_app(cfg, backend or FakeBackend(), vad_factory=FakeVAD, streams_file=tmp_path / "streams.json")


def pcm(a: np.ndarray) -> bytes:
    return (a * 32767).astype("<i2").tobytes()


def frames(a: np.ndarray):
    for i in range(0, len(a), 1600):
        yield pcm(a[i:i + 1600])


def open_audio(client, s):
    ws = client.websocket_connect(f"/ws/audio/{s['stream_id']}")
    aud = ws.__enter__()
    aud.send_text(json.dumps({"type": "auth", "key": s["key"]}))
    assert aud.receive_json()["type"] == "authed"
    return ws, aud


def wait_for(sock, kind, limit=200):
    for _ in range(limit):
        m = sock.receive_json()
        if m["type"] == kind:
            return m
    raise AssertionError(f"no {kind} message")


def test_audio_in_captions_out(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams", params={"ephemeral": "true"}).json()
        assert not (tmp_path / "streams.json").exists()          # ephemeral streams are not saved
        with client.websocket_connect(f"/ws/captions/{s['token']}") as cap:
            assert cap.receive_json()["type"] == "style"
            ctx, aud = open_audio(client, s)
            aud.send_text(json.dumps({"type": "start"}))
            wait_for(aud, "started")
            for f in frames(np.concatenate([tone(1.5), silence(1.0)])):
                aud.send_bytes(f)
                time.sleep(0.005)
            aud.send_text(json.dumps({"type": "stop"}))
            m = wait_for(aud, "stopped")
            assert m["errors"] == 0 and m["passes"] >= 1 and m["undecoded_finals"] == 0
            committed, deadline = [], time.time() + 5
            while time.time() < deadline and committed != ["w0", "w1", "w2"]:
                m = cap.receive_json()
                if m["type"] == "update":
                    committed += [w["text"] for w in m["commit"]]
            assert committed == ["w0", "w1", "w2"]
            ctx.__exit__(None, None, None)


def test_key_is_never_accepted_from_the_url_and_wrong_key_is_refused(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams").json()
        assert client.get(f"/api/streams/{s['stream_id']}", params={"key": s["key"]}).status_code == 403
        assert client.get(f"/api/streams/{s['stream_id']}", headers={"Authorization": "Bearer nope"}).status_code == 403
        assert client.get(f"/api/streams/{s['stream_id']}", headers={"Authorization": f"Bearer {s['key']}"}).status_code == 200
        assert client.get("/o/not-a-token").status_code == 404
        with client.websocket_connect(f"/ws/audio/{s['stream_id']}") as aud:
            aud.send_text(json.dumps({"type": "auth", "key": "wrong"}))
            with pytest.raises(WebSocketDisconnect) as e:
                aud.receive_json()
            assert e.value.code == 4403


def test_ephemeral_streams_need_eval_mode(tmp_path):
    with TestClient(app(tmp_path, allow_eval=False)) as client:
        client.post("/api/streams", params={"ephemeral": "true"})
        assert (tmp_path / "streams.json").exists()


def test_style_is_validated_persisted_and_broadcast(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams").json()
        with client.websocket_connect(f"/ws/captions/{s['token']}") as cap:
            cap.receive_json()
            ctx, aud = open_audio(client, s)
            aud.send_text(json.dumps({"type": "style", "preset": "bold", "size": 9, "position": "nowhere", "sent_ms": 1000}))
            m = wait_for(cap, "style")
            assert m["preset"] == "bold" and m["size"] == 1.6 and m["position"] == "middle" and m["sent_ms"] == 1000
            ctx.__exit__(None, None, None)
        saved = json.loads((tmp_path / "streams.json").read_text())
        assert saved[0]["style"]["preset"] == "bold"
        # A later subscriber gets the style without the old timestamp (PR-07 hygiene).
        with client.websocket_connect(f"/ws/captions/{s['token']}") as cap2:
            cap2.receive_json()
            replay = cap2.receive_json()
            assert replay["type"] == "style" and "sent_ms" not in replay


def test_style_metric_keeps_only_published_fresh_samples(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams").json()
        ctx, aud = open_audio(client, s)
        aud.send_text(json.dumps({"type": "style", "preset": "clean", "sent_ms": 5000}))
        wait_for(aud, "style_ack")
        post = lambda sent, applied: client.post("/api/metrics/style", json={"token": s["token"], "sent_ms": sent, "applied_ms": applied}).json()
        assert post(4000, 4020)["kept"] is False          # never published
        assert post(5000, 5000 + 60_000)["kept"] is False  # stale
        assert post(5000, 5021)["kept"] is True
        assert post(5000, 5021)["kept"] is False           # one sample per change
        assert client.post("/api/metrics/style", content=b"x" * 5000).status_code == 413
        ctx.__exit__(None, None, None)


def test_wrong_frame_size_closes_the_socket(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams", params={"ephemeral": "true"}).json()
        ctx, aud = open_audio(client, s)
        aud.send_text(json.dumps({"type": "start"}))
        wait_for(aud, "started")
        aud.send_bytes(b"\x00" * 1000)
        assert wait_for(aud, "error")["for"] == "audio"
        ctx.__exit__(None, None, None)


def test_audio_faster_than_real_time_is_refused(tmp_path):
    with TestClient(app(tmp_path, pace_slack_s=0.5)) as client:
        s = client.post("/api/streams", params={"ephemeral": "true"}).json()
        ctx, aud = open_audio(client, s)
        aud.send_text(json.dumps({"type": "start"}))
        wait_for(aud, "started")
        for f in frames(tone(3.0)):
            aud.send_bytes(f)
        assert "faster than real time" in wait_for(aud, "error")["message"]
        ctx.__exit__(None, None, None)


def test_bad_control_message_does_not_end_the_session(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams", params={"ephemeral": "true"}).json()
        ctx, aud = open_audio(client, s)
        aud.send_text("[1, 2]")
        assert wait_for(aud, "error")["for"] == "control"
        aud.send_text(json.dumps({"type": "start"}))
        assert wait_for(aud, "started")
        ctx.__exit__(None, None, None)


def test_old_socket_closing_does_not_stop_the_session_that_replaced_it(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams", params={"ephemeral": "true"}).json()
        ctx1, a1 = open_audio(client, s)
        a1.send_text(json.dumps({"type": "start"}))
        wait_for(a1, "started")
        ctx2, a2 = open_audio(client, s)
        a2.send_text(json.dumps({"type": "start"}))
        wait_for(a2, "started")
        assert wait_for(a1, "replaced")
        ctx1.__exit__(None, None, None)                 # the old tab goes away
        time.sleep(0.2)
        for f in frames(tone(1.0)):
            a2.send_bytes(f)
        a2.send_text(json.dumps({"type": "stop"}))
        m = wait_for(a2, "stopped")
        assert m["stopped"] is True and m["audio_s"] == pytest.approx(1.0)
        ctx2.__exit__(None, None, None)


def test_decode_failure_reaches_the_dashboard_but_overlays_get_a_code_only(tmp_path):
    with TestClient(app(tmp_path, FakeBackend(fail=True))) as client:
        s = client.post("/api/streams", params={"ephemeral": "true"}).json()
        with client.websocket_connect(f"/ws/captions/{s['token']}") as cap:
            cap.receive_json()
            ctx, aud = open_audio(client, s)
            aud.send_text(json.dumps({"type": "start"}))
            wait_for(aud, "started")
            for f in frames(tone(1.0)):
                aud.send_bytes(f)
            m = wait_for(cap, "status")
            assert m["error"] == "caption_error"
            deadline = time.time() + 5
            while time.time() < deadline:
                st = aud.receive_json()
                if st["type"] == "status" and st.get("recent_error"):
                    assert "decode failed" in st["recent_error"] and st["errors"] >= 1
                    break
            else:
                raise AssertionError("dashboard never saw the error")
            ctx.__exit__(None, None, None)


def test_keys_are_redacted_from_logs():
    rec = logging.LogRecord("uvicorn.error", logging.INFO, "", 0, '%s - "WebSocket %s" [accepted]',
                            ("127.0.0.1:1", "/ws/audio/abc?key=SECRET123&x=1"), None)
    RedactKeys().filter(rec)
    assert "SECRET123" not in rec.getMessage()
