"""Whisper on Apple Silicon through mlx-whisper (Metal).

Decoding settings follow report Section 3.1.2: language fixed to Arabic,
greedy decoding (temperature 0, no fallback), no timestamp tokens (the dialect
checkpoint was fine-tuned with <|notimestamps|>), a cap on tokens per pass,
and word timestamps from cross-attention DTW using the checkpoint's alignment
heads (stored in the converted weights by tools/convert_mlx.py).

`mlx_whisper.transcribe()` is not used: with word timestamps on, it moves its
seek pointer to the last word and decodes the leftover tail of the window
again, so one 8 s buffer cost about 2.4 s on the M4 Pro. Here one pass is one
encoder run, one greedy decode, and one decoder-only forward over the decoded
tokens for the alignment, reusing the encoder output (docs/ISSUES.md I-03).
"""
from __future__ import annotations

import importlib
import json
import time

import numpy as np

from lahja.backends.base import Backend, DecodeResult
from lahja.config import resolve_path
from lahja.words import Word

HOP = 160                  # samples per mel frame
TOKENS_PER_SECOND = 50     # encoder positions per second


class MLXBackend(Backend):
    name = "mlx"

    def __init__(self, cfg: dict, model_path: str | None = None):
        import mlx.core as mx
        from mlx_whisper import audio as A
        from mlx_whisper import decoding as D
        from mlx_whisper import timing as T
        from mlx_whisper.tokenizer import get_tokenizer

        tr = importlib.import_module("mlx_whisper.transcribe")
        self.mx, self.A, self.D, self.T = mx, A, D, T
        m = cfg["model"]
        self.path = str(resolve_path(model_path or m["mlx_path"]))
        self.language = m.get("language", "ar")
        self.max_tokens = int(m.get("max_tokens_per_pass", 160))
        self.no_speech_threshold = m.get("no_speech_threshold", 0.6)
        self.logprob_threshold = m.get("logprob_threshold", -1.0)
        self.model = tr.ModelHolder.get_model(self.path, mx.float16)
        want = json.loads((resolve_path(self.path) / "alignment_heads.json").read_text())
        have = np.array(self.model.alignment_heads).tolist()
        if have != want:
            raise RuntimeError(f"alignment heads {have} != checkpoint heads {want}")
        self.heads = [tuple(h) for h in have]
        self.tok = get_tokenizer(
            self.model.is_multilingual, num_languages=self.model.num_languages,
            language=self.language, task="transcribe",
        )
        self.n_mels = self.model.dims.n_mels

    def _options(self, prompt: str | None):
        return self.D.DecodingOptions(
            task="transcribe", language=self.language, temperature=0.0,
            sample_len=self.max_tokens, prompt=prompt or None,
            without_timestamps=True, fp16=True,
        )

    def _align(self, text_tokens: list[int], audio_features, num_frames: int):
        """Word timings and probabilities from the alignment heads (cf.
        mlx_whisper.timing.find_alignment, with the encoder output reused)."""
        mx, T, tok = self.mx, self.T, self.tok
        tokens = mx.array([*tok.sot_sequence, tok.no_timestamps, *text_tokens, tok.eot])
        logits, _, cross_qk = self.model.decoder(tokens[None], audio_features[None])
        sampled = logits[0][len(tok.sot_sequence): -2, : tok.eot]
        probs = mx.softmax(sampled, precise=True, axis=-1)
        token_probs = np.array(mx.take_along_axis(probs, mx.array(text_tokens)[:, None], axis=1).squeeze(1))
        w = mx.stack([cross_qk[l][0, h] for l, h in self.heads])[:, :, : max(1, num_frames // 2)]
        w = mx.softmax(w, axis=-1, precise=True).astype(mx.float32)
        mean = mx.mean(w, axis=-2, keepdims=True)
        std = mx.sqrt(mx.var(w, axis=-2, keepdims=True, ddof=0))
        w = T.median_filter(np.array((w - mean) / std), 7)
        matrix = w.mean(axis=0)[len(tok.sot_sequence): -1]
        text_idx, time_idx = T.dtw(-matrix)
        words, word_tokens = tok.split_to_word_tokens(text_tokens + [tok.eot])
        if len(word_tokens) <= 1:
            return []
        bounds = np.pad(np.cumsum([len(t) for t in word_tokens[:-1]]), (1, 0))
        jumps = np.pad(np.diff(text_idx), (1, 0), constant_values=1).astype(bool)
        jump_times = time_idx[jumps] / TOKENS_PER_SECOND
        starts, ends = jump_times[bounds[:-1]], jump_times[bounds[1:]]
        out: list[Word] = []
        for word, s, e, i, j in zip(words, starts, ends, bounds[:-1], bounds[1:]):
            text = word.strip()
            if not text:
                continue
            if out and not any(ch.isalnum() for ch in text):
                # Punctuation on its own joins the previous word, as in transcribe().
                p = out[-1]
                out[-1] = Word(p.text + text, p.start, p.end, p.prob)
                continue
            out.append(Word(text, float(s), float(e), float(np.mean(token_probs[i:j]))))
        return out

    def decode(self, audio: np.ndarray, prompt: str | None = None, align: bool = True) -> DecodeResult:
        """`align=False` skips word timing (offline scoring needs text only)."""
        mx, A = self.mx, self.A
        t0 = time.perf_counter()
        audio = audio.astype(np.float32)
        mel = A.log_mel_spectrogram(audio, n_mels=self.n_mels, padding=A.N_SAMPLES)
        mel = A.pad_or_trim(mel, A.N_FRAMES, axis=-2).astype(mx.float16)
        r = self.D.decode(self.model, mel, self._options(prompt))
        text_tokens = [t for t in r.tokens if t < self.tok.eot]
        skipped = (
            self.no_speech_threshold is not None and r.no_speech_prob > self.no_speech_threshold
            and self.logprob_threshold is not None and r.avg_logprob < self.logprob_threshold
        )
        words = [] if skipped or not text_tokens or not align else self._align(
            text_tokens, r.audio_features, len(audio) // HOP
        )
        return DecodeResult(
            words=words,
            text="" if skipped else r.text.strip(),
            seconds=time.perf_counter() - t0,
            avg_logprob=float(r.avg_logprob),
            no_speech_prob=float(r.no_speech_prob),
            compression_ratio=float(r.compression_ratio),
            extra={"no_speech_skip": skipped, "tokens": len(text_tokens)},
        )
