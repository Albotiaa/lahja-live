"""End-to-end through the FastAPI app with a fake backend and VAD: audio in
over the audio socket, captions out over the caption socket."""
import copy
import json
import time

import numpy as np
from fastapi.testclient import TestClient

from lahja import config as C
from lahja.server import create_app
from tests.fakes import FakeBackend, FakeVAD, silence, tone


def app(tmp_path, backend=None):
    cfg = copy.deepcopy(C.load())
    cfg["streaming"]["interval_s"] = 0.05
    return create_app(cfg, backend or FakeBackend(), vad_factory=FakeVAD, streams_file=tmp_path / "streams.json")


def pcm(a: np.ndarray) -> bytes:
    return (a * 32767).astype("<i2").tobytes()


def test_audio_in_captions_out(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams", params={"ephemeral": "true"}).json()
        assert not (tmp_path / "streams.json").exists()          # ephemeral streams are not saved
        with client.websocket_connect(f"/ws/captions/{s['token']}") as cap, \
             client.websocket_connect(f"/ws/audio/{s['stream_id']}?key={s['key']}") as aud:
            assert cap.receive_json()["type"] == "style"
            aud.send_text(json.dumps({"type": "start"}))
            msgs = []
            while (m := aud.receive_json())["type"] != "started":
                msgs.append(m)
            audio = np.concatenate([tone(1.5), silence(1.0)])
            for i in range(0, len(audio), 1600):
                aud.send_bytes(pcm(audio[i:i + 1600]))
                time.sleep(0.005)
            aud.send_text(json.dumps({"type": "stop"}))
            while (m := aud.receive_json())["type"] != "stopped":
                pass
            assert m["errors"] == 0 and m["passes"] >= 1
            committed = []
            deadline = time.time() + 5
            while time.time() < deadline and committed != ["w0", "w1", "w2"]:
                m = cap.receive_json()
                if m["type"] == "update":
                    committed += [w["text"] for w in m["commit"]]
            assert committed == ["w0", "w1", "w2"]


def test_wrong_key_is_refused(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams").json()
        assert client.get(f"/api/streams/{s['stream_id']}", params={"key": "nope"}).status_code == 403
        assert client.get("/o/not-a-token").status_code == 404
        assert (tmp_path / "streams.json").exists()


def test_style_is_validated_persisted_and_broadcast(tmp_path):
    with TestClient(app(tmp_path)) as client:
        s = client.post("/api/streams").json()
        with client.websocket_connect(f"/ws/captions/{s['token']}") as cap, \
             client.websocket_connect(f"/ws/audio/{s['stream_id']}?key={s['key']}") as aud:
            cap.receive_json()
            aud.send_text(json.dumps({"type": "style", "preset": "bold", "size": 9, "position": "nowhere"}))
            m = cap.receive_json()
            assert m["type"] == "style" and m["preset"] == "bold" and m["size"] == 1.6 and m["position"] == "middle"
        saved = json.loads((tmp_path / "streams.json").read_text())
        assert saved[0]["style"]["preset"] == "bold"


def test_decode_failure_is_reported_not_silent(tmp_path):
    with TestClient(app(tmp_path, FakeBackend(fail=True))) as client:
        s = client.post("/api/streams", params={"ephemeral": "true"}).json()
        with client.websocket_connect(f"/ws/captions/{s['token']}") as cap, \
             client.websocket_connect(f"/ws/audio/{s['stream_id']}?key={s['key']}") as aud:
            cap.receive_json()
            aud.send_text(json.dumps({"type": "start"}))
            audio = tone(1.0)
            for i in range(0, len(audio), 1600):
                aud.send_bytes(pcm(audio[i:i + 1600]))
            deadline = time.time() + 5
            got_error = False
            while time.time() < deadline and not got_error:
                m = cap.receive_json()
                got_error = m["type"] == "status" and "decode failed" in m.get("error", "")
            assert got_error
