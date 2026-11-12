"""Per-stream state: VAD-cut utterances, the decoding buffer and the commit
policy (report Section 1.4, Figure 3).

Audio arrives in 100 ms frames. The VAD decides where speech starts and
ends. During speech the frames go into the current utterance buffer, which
the worker re-decodes every `interval_s`; LocalAgreement-2 commits the words
two passes agree on and the rest are drafts. When the speaker pauses for
`min_silence_ms` the utterance is closed, decoded once more in full, and all
of its words are committed. If an utterance runs longer than `max_buffer_s`
the buffer is trimmed to the end of the last committed word, so decoding
cost stays bounded.

All times are stream seconds: seconds of audio since the first frame the
server received for this stream.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from difflib import SequenceMatcher

from lahja.delivery.normalise import for_scoring
from lahja.engine.loopguard import collapse_loops
from lahja.engine.policy import LocalAgreement
from lahja.engine.prompt import build_prompt
from lahja.words import Word

SR = 16000
HISTORY_S = 3.0
SAFETY_FLUSH_S = 28.0   # Whisper's window is 30 s; never let a buffer reach it
TRIM_MARGIN_S = 0.5
MAX_PENDING_FINALS = 8  # closed utterances waiting to be decoded; beyond this the oldest is dropped (counted)


@dataclass
class Job:
    stream_id: str
    kind: str              # "partial" | "final"
    audio: np.ndarray
    start_sample: int
    prompt: str | None
    created: float = field(default_factory=time.monotonic)
    session: object | None = None   # set by the engine: results go back to this exact session

    @property
    def end_s(self) -> float:
        return (self.start_sample + len(self.audio)) / SR


@dataclass
class Update:
    stream_id: str
    kind: str
    commit: list[Word]
    drafts: list[Word]
    audio_end_s: float     # stream time of the end of the decoded audio
    decode_s: float
    seq: int
    no_speech_skip: bool = False   # the backend judged the buffer non-speech and returned nothing


class StreamSession:
    def __init__(self, stream_id: str, cfg: dict, vad):
        s = cfg["streaming"]
        self.stream_id = stream_id
        self.vad = vad
        self.interval_s = float(s["interval_s"])
        self.max_buffer = int(float(s["max_buffer_s"]) * SR)
        self.min_audio = int(float(s["min_audio_s"]) * SR)
        self.use_prompt = s.get("prompt", "vocabulary") == "vocabulary"
        self.prompt_max_tokens = int(s.get("prompt_max_tokens", 224))
        self.clear_after = float(cfg["overlay"]["clear_after_silence_s"])
        self.draft_holdback_s = float(s.get("draft_holdback_s", 0.0))
        self.loop_max_repeats = int(s.get("loop_guard_max_repeats", 3))
        self.show_drafts = bool(s.get("show_drafts", True))
        self.draft_min_passes = int(s.get("draft_min_passes", 1))
        self._prev_drafts: list[str] = []
        self.policy = LocalAgreement(int(s.get("agreement_n", 2)))

        self.samples_in = 0
        self._hist = np.zeros(0, dtype=np.float32)
        self._hist_start = 0
        self.in_utt = False
        self.buf = np.zeros(0, dtype=np.float32)
        self.buf_start = 0
        self.finals: deque[tuple[np.ndarray, int]] = deque()
        self._dirty = False
        self._last_partial = -1e9
        self.last_speech_end_s = 0.0
        self._cleared = True
        self.prompt: str | None = None
        self.seq = 0
        self.passes = 0
        self.decode_failures = 0
        self.dropped_finals = 0      # closed utterances never decoded (failure or overload)
        self.no_speech_skips = 0

    # ------------------------------------------------------------ input
    def set_vocabulary(self, words: list[str]) -> None:
        self.prompt = build_prompt(words, self.prompt_max_tokens) if self.use_prompt else None

    def _hist_slice(self, a: int, b: int) -> np.ndarray:
        a = max(a, self._hist_start)
        return self._hist[a - self._hist_start: b - self._hist_start].copy()

    def push(self, chunk: np.ndarray) -> None:
        """Add one frame of 16 kHz float32 audio."""
        self._hist = np.concatenate([self._hist, chunk])
        self.samples_in += len(chunk)
        excess = len(self._hist) - int(HISTORY_S * SR)
        if excess > 0:
            self._hist = self._hist[excess:]
            self._hist_start += excess
        if self.in_utt:
            self.buf = np.concatenate([self.buf, chunk])
        for ev in self.vad.process(chunk):
            if ev.kind == "start" and not self.in_utt:
                self.in_utt = True
                self._cleared = False
                self.buf_start = max(ev.sample, self._hist_start)
                self.buf = self._hist_slice(self.buf_start, self.samples_in)
            elif ev.kind == "end" and self.in_utt:
                end = max(ev.sample, self.buf_start)
                self._queue_final(self.buf[: end - self.buf_start].copy(), self.buf_start)
                self.in_utt = False
                self.buf = np.zeros(0, dtype=np.float32)
                self.last_speech_end_s = end / SR
        if self.in_utt:
            self._dirty = True
            if len(self.buf) >= int(SAFETY_FLUSH_S * SR):
                # Nothing was committed for almost 30 s: close the utterance here.
                self._queue_final(self.buf.copy(), self.buf_start)
                self.buf_start += len(self.buf)
                self.buf = np.zeros(0, dtype=np.float32)

    def end_of_stream(self) -> None:
        if self.in_utt:
            self._queue_final(self.buf.copy(), self.buf_start)
            self.in_utt = False
            self.buf = np.zeros(0, dtype=np.float32)
            self.last_speech_end_s = self.samples_in / SR

    # ------------------------------------------------------------ decoding
    def next_job(self, now: float | None = None) -> Job | None:
        now = time.monotonic() if now is None else now
        if self.finals:
            audio, start = self.finals[0]
            return Job(self.stream_id, "final", audio, start, self.prompt)
        if (self.in_utt and self._dirty and len(self.buf) >= self.min_audio
                and now - self._last_partial >= self.interval_s):
            self._dirty = False
            self._last_partial = now
            return Job(self.stream_id, "partial", self.buf.copy(), self.buf_start, self.prompt)
        return None

    def _queue_final(self, audio: np.ndarray, start: int) -> None:
        if len(audio) < self.min_audio:
            # Too short to decode reliably (Whisper would see 30 s of padding):
            # commit what the viewer already saw instead, via an empty final.
            audio = np.zeros(0, dtype=np.float32)
        self.finals.append((audio, start))
        while len(self.finals) > MAX_PENDING_FINALS:
            self.finals.popleft()
            self.dropped_finals += 1

    def apply(self, job: Job, words_rel: list[Word], decode_s: float, no_speech_skip: bool = False) -> Update:
        self.passes += 1
        self.no_speech_skips += int(no_speech_skip)
        offset = job.start_sample / SR
        words = [w.shifted(offset) for w in words_rel]
        if self.loop_max_repeats > 0:
            words = collapse_loops(words, self.loop_max_repeats)
        if job.kind == "final":
            if self.finals and self.finals[0][1] == job.start_sample:
                self.finals.popleft()
            # An empty final (too short, or its decode failed) commits the last drafts.
            commit, drafts = (self.policy.flush(words) if len(job.audio) else self.policy.flush()), []
            self._prev_drafts = []
        else:
            commit, drafts = self.policy.update(words)
            self._maybe_trim()
            if self.draft_holdback_s > 0:
                # A draft that ends this close to the end of the buffer is
                # probably a word still being spoken; showing it invites a rewrite.
                cutoff = job.end_s - self.draft_holdback_s
                drafts = [w for w in drafts if w.end <= cutoff]
            drafts = self._stable(drafts)
        self.seq += 1
        return Update(self.stream_id, job.kind, commit, drafts, job.end_s, decode_s, self.seq, no_speech_skip)

    def _stable(self, drafts: list[Word]) -> list[Word]:
        """Display filter for drafts (dev analysis: 97% of rewritten drafts had
        been seen in only one pass). With draft_min_passes = 2 a draft is shown
        only if the previous pass produced the same word in the aligned position
        of its draft tail; show_drafts = False shows committed words only."""
        keys = [for_scoring(w.text) for w in drafts]
        prev, self._prev_drafts = self._prev_drafts, keys
        if not self.show_drafts:
            return []
        if self.draft_min_passes < 2:
            return drafts
        sm = SequenceMatcher(a=prev, b=keys, autojunk=False)
        seen = {b.b + i for b in sm.get_matching_blocks() for i in range(b.size)}
        out = []
        for i, w in enumerate(drafts):   # keep a prefix: never show a later word without the earlier ones
            if i not in seen:
                break
            out.append(w)
        return out

    def _maybe_trim(self) -> None:
        if not self.in_utt or len(self.buf) <= self.max_buffer:
            return
        # Keep a margin before the committed end: word end times are approximate,
        # and the overlap rules remove the re-decoded tail.
        cut = int(round((self.policy.last_committed_end - TRIM_MARGIN_S) * SR))
        drop = cut - self.buf_start
        if 0 < drop < len(self.buf):
            self.buf = self.buf[drop:]
            self.buf_start = cut

    def should_clear(self) -> bool:
        """True once per silence, when captions should leave the screen."""
        if self._cleared or self.in_utt or self.finals:
            return False
        if self.samples_in / SR - self.last_speech_end_s >= self.clear_after:
            self._cleared = True
            return True
        return False
