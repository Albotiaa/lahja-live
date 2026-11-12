"""The decoding worker: one loop that serves every active stream.

Each tick it collects at most one job per stream (closing utterances first),
decodes them with the backend in a single worker thread, applies the results
to each stream's commit policy and hands the updates to `on_update`. Backends
that can batch (CTranslate2 on the L4) decode all jobs of a tick in one GPU
pass; on the Mac they run one after another.

A decoding failure is logged and reported to the stream as an error update;
it never turns into an empty caption that looks like silence.
"""
from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Awaitable, Callable

from lahja.backends.base import Backend
from lahja.engine.stream_manager import Job, StreamSession, Update

log = logging.getLogger("lahja.worker")

OnUpdate = Callable[[Update], Awaitable[None]]
OnClear = Callable[[str], Awaitable[None]]
OnError = Callable[[str, str], Awaitable[None]]


class Engine:
    def __init__(self, backend: Backend, on_update: OnUpdate, on_clear: OnClear,
                 on_error: OnError | None = None, tick_s: float = 0.05):
        self.backend = backend
        self.on_update = on_update
        self.on_clear = on_clear
        self.on_error = on_error
        self.tick_s = tick_s
        self.sessions: dict[str, StreamSession] = {}
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="decode")
        self._task: asyncio.Task | None = None
        self._stopping = False
        self.stats = {"passes": 0, "batches": 0, "errors": 0, "busy_s": 0.0}

    def add(self, session: StreamSession) -> None:
        self.sessions[session.stream_id] = session

    def remove(self, stream_id: str) -> None:
        self.sessions.pop(stream_id, None)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="lahja-engine")
            self._task.add_done_callback(self._task_done)

    def _task_done(self, task: asyncio.Task) -> None:
        if not task.cancelled() and task.exception() is not None:
            log.error("engine loop died", exc_info=task.exception())

    async def stop(self) -> None:
        self._stopping = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._pool.shutdown(wait=False)

    async def drain(self, stream_id: str, timeout: float = 60.0) -> None:
        """Wait until a stream has no closed utterances left to decode."""
        t0 = time.monotonic()
        s = self.sessions.get(stream_id)
        while s is not None and s.finals and time.monotonic() - t0 < timeout:
            await asyncio.sleep(self.tick_s)

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        while not self._stopping:
            now = time.monotonic()
            jobs: list[Job] = []
            for s in list(self.sessions.values()):
                job = s.next_job(now)
                if job is not None:
                    jobs.append(job)
                elif s.should_clear():
                    await self.on_clear(s.stream_id)
            if not jobs:
                await asyncio.sleep(self.tick_s)
                continue
            t0 = time.perf_counter()
            try:
                results = await loop.run_in_executor(
                    self._pool, self.backend.decode_batch,
                    [j.audio for j in jobs], [j.prompt for j in jobs],
                )
            except Exception as exc:  # report, never swallow
                self.stats["errors"] += 1
                log.exception("decoding pass failed for %d job(s)", len(jobs))
                for j in jobs:
                    s = self.sessions.get(j.stream_id)
                    if s is not None and j.kind == "final" and s.finals:
                        s.finals.popleft()   # do not retry forever on a poisoned buffer
                    if self.on_error:
                        await self.on_error(j.stream_id, f"decode failed: {exc!r}")
                await asyncio.sleep(self.tick_s)
                continue
            busy = time.perf_counter() - t0
            self.stats["batches"] += 1
            self.stats["passes"] += len(jobs)
            self.stats["busy_s"] += busy
            for job, res in zip(jobs, results):
                s = self.sessions.get(job.stream_id)
                if s is None:
                    continue
                upd = s.apply(job, res.words, res.seconds)
                await self.on_update(upd)
