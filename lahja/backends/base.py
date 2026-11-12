"""Recogniser backend interface.

The engine, the cleaner and the evaluation harness only see this interface,
so the same code runs on the Mac (MLX on Metal) and on the NVIDIA L4
(CTranslate2 / faster-whisper).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import numpy as np

from lahja.words import Word


@dataclass
class DecodeResult:
    words: list[Word]                # times relative to the start of `audio`
    text: str
    seconds: float                   # wall time spent decoding
    avg_logprob: float = float("nan")
    no_speech_prob: float = float("nan")
    compression_ratio: float = float("nan")
    extra: dict = field(default_factory=dict)


class Backend(ABC):
    name: str = "base"

    @abstractmethod
    def decode(self, audio: np.ndarray, prompt: str | None = None) -> DecodeResult:
        """Decode one buffer of 16 kHz mono float32 audio (at most 30 s)."""

    def decode_batch(
        self, audios: list[np.ndarray], prompts: list[str | None]
    ) -> list[DecodeResult]:
        """Decode several streams' buffers. Backends that can batch on the
        GPU override this; the default decodes them one after another."""
        return [self.decode(a, p) for a, p in zip(audios, prompts)]

    def warmup(self) -> None:
        self.decode(np.zeros(16000, dtype=np.float32))


def make_backend(cfg: dict) -> Backend:
    kind = cfg["model"]["backend"]
    if kind == "mlx":
        from lahja.backends.mlx_backend import MLXBackend
        return MLXBackend(cfg)
    if kind == "faster_whisper":
        from lahja.backends.faster_whisper_backend import FasterWhisperBackend
        return FasterWhisperBackend(cfg)
    raise ValueError(f"unknown backend {kind!r}")
