"""Silero VAD wrapper with hysteresis and pre-roll (FR-02).

Silero v5 scores 512-sample (32 ms) windows at 16 kHz. Speech starts when the
score reaches `threshold`; it ends after `min_silence_ms` of scores below
`threshold - 0.15`. `speech_pad_ms` of audio before the start is kept so the
first syllable is not cut.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

WINDOW = 512
SR = 16000


@dataclass
class VadEvent:
    kind: str          # "start" | "end"
    sample: int        # stream sample index where speech starts or ends


class SileroVAD:
    def __init__(self, threshold: float = 0.5, min_silence_ms: int = 500, speech_pad_ms: int = 200):
        import torch
        from silero_vad import load_silero_vad

        self._torch = torch
        self.model = load_silero_vad()
        self.threshold = threshold
        self.neg_threshold = max(0.0, threshold - 0.15)
        self.min_silence = int(min_silence_ms * SR / 1000)
        self.pad = int(speech_pad_ms * SR / 1000)
        self.in_speech = False
        self._silence_run = 0
        self._pending = np.zeros(0, dtype=np.float32)
        self._consumed = 0          # samples already scored
        self.last_prob = 0.0

    def reset(self) -> None:
        self.model.reset_states()
        self.in_speech = False
        self._silence_run = 0
        self._pending = np.zeros(0, dtype=np.float32)
        self._consumed = 0

    def process(self, audio: np.ndarray) -> list[VadEvent]:
        """Score new audio; return speech start/end events in stream samples."""
        events: list[VadEvent] = []
        self._pending = np.concatenate([self._pending, audio])
        while len(self._pending) >= WINDOW:
            win, self._pending = self._pending[:WINDOW], self._pending[WINDOW:]
            with self._torch.no_grad():
                p = float(self.model(self._torch.from_numpy(win), SR).item())
            self.last_prob = p
            start_of_win = self._consumed
            self._consumed += WINDOW
            if not self.in_speech:
                if p >= self.threshold:
                    self.in_speech = True
                    self._silence_run = 0
                    events.append(VadEvent("start", max(0, start_of_win - self.pad)))
            else:
                if p < self.neg_threshold:
                    self._silence_run += WINDOW
                    if self._silence_run >= self.min_silence:
                        self.in_speech = False
                        end = self._consumed - self._silence_run + self.pad
                        events.append(VadEvent("end", min(end, self._consumed)))
                        self._silence_run = 0
                else:
                    self._silence_run = 0
        return events
