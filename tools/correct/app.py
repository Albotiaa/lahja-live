"""Local transcript-correction page for the own test set.

    python -m tools.correct.app        # then open http://127.0.0.1:8766

Reads draft transcripts from data/manifests/own_drafts.jsonl and appends each
correction to data/manifests/own_corrections.jsonl (the latest entry per
segment wins, so nothing is ever overwritten). Runs on localhost only.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from lahja.config import ROOT

DRAFTS = ROOT / "data" / "manifests" / "own_drafts.jsonl"
CORR = ROOT / "data" / "manifests" / "own_corrections.jsonl"
HERE = Path(__file__).parent
CONTENT = {"talk", "gaming", "music", "guests", "other"}
STATUS = {"ok", "unusable"}

app = FastAPI(title="Lahja Live correction")


def drafts() -> dict[str, dict]:
    if not DRAFTS.exists():
        return {}
    return {d["id"]: d for d in (json.loads(l) for l in DRAFTS.read_text(encoding="utf-8").splitlines() if l.strip())}


def corrections() -> dict[str, dict]:
    out: dict[str, dict] = {}
    if CORR.exists():
        for l in CORR.read_text(encoding="utf-8").splitlines():
            if l.strip():
                c = json.loads(l)
                out[c["id"]] = c
    return out


class Correction(BaseModel):
    id: str
    text: str
    status: str = "ok"
    content: str = "talk"
    overlap: bool = False


@app.get("/")
async def index():
    return FileResponse(HERE / "index.html")


@app.get("/api/items")
async def items():
    d, c = drafts(), corrections()
    return [{"id": k, "creator": v["creator"], "dialect": v.get("dialect"), "duration": v["duration"],
             "draft": v["draft"], "correction": c.get(k)} for k, v in d.items()]


@app.get("/audio/{seg_id}")
async def audio(seg_id: str):
    d = drafts().get(seg_id)
    if d is None:
        raise HTTPException(404)
    return FileResponse(ROOT / d["audio"], media_type="audio/wav")


@app.post("/api/correct")
async def correct(c: Correction):
    d = drafts().get(c.id)
    if d is None or c.status not in STATUS or c.content not in CONTENT:
        raise HTTPException(400, "unknown segment or bad field")
    row = {"id": c.id, "text": c.text.strip(), "status": c.status, "content": c.content, "overlap": c.overlap,
           "draft": d["draft"], "creator": d["creator"], "dialect": d.get("dialect"), "saved": time.strftime("%Y-%m-%dT%H:%M:%S")}
    CORR.parent.mkdir(parents=True, exist_ok=True)
    with open(CORR, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8766)
