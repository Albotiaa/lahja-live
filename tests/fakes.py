"""Test doubles: an energy VAD and a backend that 'recognises' tones.

FakeVAD calls any 100 ms frame with RMS above a threshold speech. FakeBackend
turns each 0.5 s of non-silent audio into one word "w<k>" where k is the
absolute half-second index (so re-decoding the same audio gives the same
words, as a real model mostly does), with start/end times relative to the
buffer.
"""
from __future__ import annotations

import numpy as np

from lahja.backends.base import Backend, DecodeResult
from lahja.engine.vad import VadEvent
from lahja.words import Word

SR = 16000


class FakeVAD:
    def __init__(self, min_silence_frames: int = 5):
        self.in_speech = False
        self.consumed = 0
        self.silent_run = 0
        self.min_silence = min_silence_frames
        self.last_prob = 0.0

    def process(self, chunk: np.ndarray) -> list[VadEvent]:
        events = []
        loud = float(np.sqrt(np.mean(chunk ** 2))) > 0.01 if len(chunk) else False
        self.last_prob = 1.0 if loud else 0.0
        start = self.consumed
        self.consumed += len(chunk)
        if loud:
            self.silent_run = 0
            if not self.in_speech:
                self.in_speech = True
                events.append(VadEvent("start", start))
        elif self.in_speech:
            self.silent_run += 1
            if self.silent_run >= self.min_silence:
                self.in_speech = False
                events.append(VadEvent("end", self.consumed - self.silent_run * len(chunk)))
                self.silent_run = 0
        return events


def tone(seconds: float, amp: float = 0.2) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    return (amp * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(seconds * SR), dtype=np.float32)


class FakeBackend(Backend):
    name = "fake"

    def __init__(self, fail: bool = False):
        self.calls = 0
        self.fail = fail
        self.offset_hint = 0.0   # set by tests that need absolute word ids

    def decode(self, audio: np.ndarray, prompt: str | None = None, align: bool = True) -> DecodeResult:
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        words = []
        half = SR // 2
        for k in range(len(audio) // half):
            seg = audio[k * half:(k + 1) * half]
            if np.sqrt(np.mean(seg ** 2)) > 0.01:
                words.append(Word(f"w{k}", k * 0.5, k * 0.5 + 0.45, 0.9))
        return DecodeResult(words, " ".join(w.text for w in words), 0.001)

    def warmup(self) -> None:
        pass
