"""Publish-subscribe hub keyed by overlay token.

Every overlay page (and the dashboard preview) for a stream subscribes with
the stream's overlay token and receives the same messages: caption updates,
style changes and clears. A late subscriber first receives the current style
and the words currently on screen, so reloading the overlay in LIVE Studio or
OBS mid-stream does not leave it blank or unstyled.
"""
from __future__ import annotations

import asyncio
import logging
from collections import defaultdict

log = logging.getLogger("lahja.hub")

QUEUE_MAX = 256


class Hub:
    def __init__(self):
        self._subs: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._style: dict[str, dict] = {}
        self._screen: dict[str, dict] = {}   # last committed tail and drafts
        self.dropped_messages = 0

    def subscribe(self, token: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_MAX)
        self._subs[token].add(q)
        if token in self._style:
            q.put_nowait(self._style[token])
        if token in self._screen:
            q.put_nowait(self._screen[token])
        return q

    def unsubscribe(self, token: str, q: asyncio.Queue) -> None:
        self._subs[token].discard(q)

    def subscribers(self, token: str) -> int:
        return len(self._subs.get(token, ()))

    def publish(self, token: str, msg: dict) -> None:
        kind = msg.get("type")
        if kind == "style":
            # Stored without the dashboard's timestamp: a page that subscribes later
            # must not report the age of an old change as style latency (PR-07).
            self._style[token] = {k: v for k, v in msg.items() if k != "sent_ms"}
        elif kind == "update":
            prev = self._screen.get(token, {"commit": []})
            tail = (prev.get("commit", []) + msg.get("commit", []))[-40:]
            self._screen[token] = {"type": "snapshot", "commit": tail, "drafts": msg.get("drafts", [])}
        elif kind == "clear":
            self._screen.pop(token, None)
        for q in list(self._subs.get(token, ())):
            if q.full():
                # A stalled client must not block the stream; it loses its oldest message.
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                self.dropped_messages += 1
                log.warning("overlay queue full for token %s…, dropped oldest message", token[:4])
            q.put_nowait(msg)
