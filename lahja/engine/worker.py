"""The decoding worker: one loop that serves every active stream.

Each tick it collects at most one job per stream (closing utterances first),
decodes them with the backend in a single worker thread, applies the results
to each stream's commit policy and hands the updates to `on_update`. Backends
that can batch (CTranslate2 on the L4) decode all jobs of a tick in one GPU
pass; on the Mac they run one after another.

Failure handling (docs/ISSUES.md I-10):
* a decoding failure is logged and reported to the stream's dashboard; it
  never turns into an empty caption that looks like silence;
* if a batched pass fails, each job is retried alone, so one bad buffer
  cannot cost other streams their words;
* an exception while applying or publishing one result is contained to that
  stream;
* if the loop itself dies, the exception is kept in `fatal` and the server
  reports itself unhealthy instead of silently accepting audio.
"""
from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Awaitable, Callable

from lahja.backends.base import Backend, DecodeResult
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
        self.fatal: BaseException | None = None
        self.stats = {"passes": 0, "batches": 0, "errors": 0, "busy_s": 0.0, "stale_results": 0}

    def add(self, session: StreamSession) -> None:
        self.sessions[session.stream_id] = session

    def remove(self, stream_id: str, session: StreamSession | None = None) -> None:
        if session is None or self.sessions.get(stream_id) is session:
            self.sessions.pop(stream_id, None)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="lahja-engine")
            self._task.add_done_callback(self._task_done)

    def _task_done(self, task: asyncio.Task) -> None:
        if task.cancelled() or self._stopping:
            return
        self.fatal = task.exception() or RuntimeError("engine loop exited")
        log.critical("engine loop died; captions stopped for every stream", exc_info=self.fatal)

    @property
    def healthy(self) -> bool:
        return self.fatal is None and self._task is not None and not self._task.done()

    async def stop(self) -> None:
        self._stopping = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._pool.shutdown(wait=False)

    async def drain(self, session: StreamSession, timeout: float = 60.0) -> int:
        """Wait until a session has no closed utterances left to decode.
        Returns how many were still undecoded when it gave up (0 = all done)."""
        t0 = time.monotonic()
        while session.finals and time.monotonic() - t0 < timeout and self.healthy:
            await asyncio.sleep(self.tick_s)
        left = len(session.finals)
        if left:
            log.warning("stream %s: %d closed utterance(s) left undecoded (healthy=%s)",
                        session.stream_id, left, self.healthy)
        return left

    async def _report(self, stream_id: str, message: str) -> None:
        if self.on_error is None:
            return
        try:
            await self.on_error(stream_id, message)
        except Exception:
            log.exception("on_error failed for stream %s", stream_id)

    def _decode_each(self, jobs: list[Job]) -> list[DecodeResult | BaseException]:
        """Runs in the worker thread: one batch, or one job at a time if the batch fails.
        Empty jobs (finals too short to decode) are not sent to the backend."""
        real = [j for j in jobs if len(j.audio)]
        done = self._decode_real(real) if real else []
        it = iter(done)
        return [next(it) if len(j.audio) else DecodeResult([], "", 0.0) for j in jobs]

    def _decode_real(self, jobs: list[Job]) -> list[DecodeResult | BaseException]:
        try:
            res = self.backend.decode_batch([j.audio for j in jobs], [j.prompt for j in jobs])
            if len(res) != len(jobs):
                raise RuntimeError(f"backend returned {len(res)} results for {len(jobs)} jobs")
            return list(res)
        except Exception as batch_exc:
            if len(jobs) == 1:
                return [batch_exc]
            log.warning("batched pass failed (%r); retrying %d jobs one by one", batch_exc, len(jobs))
            out: list[DecodeResult | BaseException] = []
            for j in jobs:
                try:
                    out.append(self.backend.decode(j.audio, j.prompt))
                except Exception as exc:
                    out.append(exc)
            return out

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        while not self._stopping:
            now = time.monotonic()
            jobs: list[Job] = []
            for s in list(self.sessions.values()):
                job = s.next_job(now)
                if job is not None:
                    job.session = s
                    jobs.append(job)
                elif s.should_clear():
                    try:
                        await self.on_clear(s.stream_id)
                    except Exception:
                        log.exception("on_clear failed for stream %s", s.stream_id)
            if not jobs:
                await asyncio.sleep(self.tick_s)
                continue
            t0 = time.perf_counter()
            results = await loop.run_in_executor(self._pool, self._decode_each, jobs)
            self.stats["batches"] += 1
            self.stats["busy_s"] += time.perf_counter() - t0
            for job, res in zip(jobs, results, strict=True):
                s = job.session
                if self.sessions.get(job.stream_id) is not s:
                    self.stats["stale_results"] += 1   # session was replaced while decoding
                    continue
                if isinstance(res, BaseException):
                    self.stats["errors"] += 1
                    log.error("decode failed for stream %s (%s job): %r", job.stream_id, job.kind, res)
                    s.decode_failures += 1
                    await self._report(job.stream_id, f"decode failed: {res!r}")
                    if job.kind != "final":
                        continue
                    # Never retry a poisoned buffer; commit the drafts the viewer already saw.
                    s.dropped_finals += 1
                    job.audio = job.audio[:0]
                    res = DecodeResult([], "", 0.0)
                self.stats["passes"] += 1
                try:
                    upd = s.apply(job, res.words, res.seconds,
                                  no_speech_skip=bool(res.extra.get("no_speech_skip")))
                    await self.on_update(upd)
                except Exception as exc:
                    self.stats["errors"] += 1
                    log.exception("applying result failed for stream %s", job.stream_id)
                    await self._report(job.stream_id, f"internal error: {exc!r}")
