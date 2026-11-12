"""Whisper on an NVIDIA GPU through CTranslate2 (the faster-whisper engine).

UNTESTED until the first L4 session (docs/LIMITATIONS.md): written against the
CTranslate2 4.x `Whisper` API and faster-whisper's feature extractor.

Why not faster-whisper's `transcribe()`: it decodes one file at a time (or one
file in batched chunks). Lahja Live needs one GPU pass over the buffers of
*several* streams every interval (report Section 1.4), so this backend calls
CTranslate2 directly:

1. log-Mel features for every buffer, padded to 30 s, stacked into a batch;
2. `encode` once for the batch;
3. `generate` with greedy decoding and a per-stream prompt; CTranslate2
   requires <|startoftranscript|> at the same position for every item, so all
   prompts are left-padded to the same token count;
4. `align` with the checkpoint's alignment heads for word timings and token
   probabilities.

Conversion (once, on the GPU machine):
    ct2-transformers-converter --model oddadmix/whisper-large-v3-turbo-arabic-dialectal-v2 \
        --output_dir models/ct2/turbo-dialectal-v2 --quantization int8_float16
    # the checkpoint ships processor_config.json, not preprocessor_config.json:
    cp models/hf/openai__whisper-large-v3-turbo/preprocessor_config.json models/ct2/turbo-dialectal-v2/
"""
from __future__ import annotations

import json
import time

import numpy as np

from lahja.backends.base import Backend, DecodeResult
from lahja.config import resolve_path
from lahja.words import Word

SR = 16000
N_SAMPLES = 30 * SR
TOKENS_PER_SECOND = 50


class FasterWhisperBackend(Backend):
    name = "faster_whisper"

    def __init__(self, cfg: dict):
        import ctranslate2
        from faster_whisper.feature_extractor import FeatureExtractor
        from faster_whisper.tokenizer import Tokenizer
        from tokenizers import Tokenizer as HFTokenizer

        m = cfg["model"]
        path = resolve_path(m["ct2_path"])
        self.model = ctranslate2.models.Whisper(str(path), device="cuda", compute_type="int8_float16")
        pre = json.loads((path / "preprocessor_config.json").read_text())
        self.features = FeatureExtractor(feature_size=pre.get("feature_size", 128))
        hf_tok = HFTokenizer.from_file(str(path / "tokenizer.json"))
        self.tok = Tokenizer(hf_tok, multilingual=True, task="transcribe", language=m.get("language", "ar"))
        self.max_tokens = int(m.get("max_tokens_per_pass", 160))
        self.heads = [tuple(h) for h in m["alignment_heads"]]
        self.no_speech_threshold = m.get("no_speech_threshold", 0.6)
        self.logprob_threshold = m.get("logprob_threshold", -1.0)

    def _prompt_tokens(self, prompt: str | None) -> list[int]:
        sot = list(self.tok.sot_sequence) + [self.tok.no_timestamps]
        if not prompt:
            return sot
        prev = self.tok.encode(" " + prompt.strip())[-223:]
        return [self.tok.sot_prev] + prev + sot

    def decode(self, audio: np.ndarray, prompt: str | None = None) -> DecodeResult:
        return self.decode_batch([audio], [prompt])[0]

    def decode_batch(self, audios: list[np.ndarray], prompts: list[str | None]) -> list[DecodeResult]:
        import ctranslate2

        t0 = time.perf_counter()
        feats = []
        for a in audios:
            a = a.astype(np.float32)[:N_SAMPLES]
            padded = np.pad(a, (0, N_SAMPLES - len(a)))
            feats.append(self.features(padded)[:, :3000])
        enc = self.model.encode(ctranslate2.StorageView.from_array(np.stack(feats).astype(np.float32)), to_cpu=False)

        toks = [self._prompt_tokens(p) for p in prompts]
        width = max(len(t) for t in toks)
        # Left-pad with copies of <|startofprev|> so <|startoftranscript|> lines up across the batch.
        toks = [[self.tok.sot_prev] * (width - len(t)) + t if len(t) < width else t for t in toks]
        gen = self.model.generate(enc, toks, beam_size=1, max_length=width + self.max_tokens,
                                  return_scores=True, return_no_speech_prob=True, suppress_blank=True)
        results = []
        for i, g in enumerate(gen):
            text_tokens = [t for t in g.sequences_ids[0] if t < self.tok.eot]
            n = max(1, len(text_tokens))
            avg_logprob = g.scores[0] / n if g.scores else float("nan")
            skipped = (self.no_speech_threshold is not None and g.no_speech_prob > self.no_speech_threshold
                       and self.logprob_threshold is not None and avg_logprob < self.logprob_threshold)
            words: list[Word] = []
            if text_tokens and not skipped:
                words = self._align(enc, i, text_tokens, len(audios[i]) // 160)
            results.append(DecodeResult(
                words=words, text="" if skipped else self.tok.decode(text_tokens).strip(),
                seconds=(time.perf_counter() - t0) / len(audios), avg_logprob=avg_logprob,
                no_speech_prob=g.no_speech_prob, extra={"batch": len(audios), "no_speech_skip": skipped},
            ))
        return results

    def _align(self, enc, i: int, text_tokens: list[int], num_frames: int) -> list[Word]:
        import ctranslate2

        sub = ctranslate2.StorageView.from_array(np.array(enc)[i:i + 1]) if len(np.array(enc)) > 1 else enc
        res = self.model.align(sub, list(self.tok.sot_sequence), [text_tokens], num_frames,
                               median_filter_width=7)[0]
        pairs = res.alignments
        token_probs = res.text_token_probs
        words, word_tokens = self.tok.split_to_word_tokens(text_tokens + [self.tok.eot])
        if len(word_tokens) <= 1:
            return []
        text_idx = np.array([p[0] for p in pairs])
        time_idx = np.array([p[1] for p in pairs])
        bounds = np.pad(np.cumsum([len(t) for t in word_tokens[:-1]]), (1, 0))
        jumps = np.pad(np.diff(text_idx), (1, 0), constant_values=1).astype(bool)
        jump_times = time_idx[jumps] / TOKENS_PER_SECOND
        out = []
        for w, s, e, a, b in zip(words, jump_times[bounds[:-1]], jump_times[bounds[1:]], bounds[:-1], bounds[1:]):
            t = w.strip()
            if t:
                out.append(Word(t, float(s), float(e), float(np.mean(token_probs[a:b]))))
        return out
