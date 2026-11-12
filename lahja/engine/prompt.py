"""Vocabulary prompt (FR-05).

The streamer's vocabulary (their name, game titles, slang) is passed to the
decoder as the initial prompt. Whisper keeps at most n_text_ctx // 2 - 1 =
223 prompt tokens; the report caps it at 224. Words are added in the order the
streamer listed them until the next one would exceed the limit, so the most
important words are never the ones cut.
"""
from __future__ import annotations

from functools import lru_cache


@lru_cache(maxsize=1)
def _tokenizer():
    from mlx_whisper.tokenizer import get_tokenizer
    return get_tokenizer(multilingual=True, num_languages=100, language="ar", task="transcribe")


def count_tokens(text: str) -> int:
    try:
        return len(_tokenizer().encode(" " + text.strip()))
    except ImportError:  # no Whisper tokenizer available: conservative estimate
        return len(text.encode("utf-8")) // 2 + 1


def build_prompt(vocabulary: list[str], max_tokens: int = 224) -> str | None:
    kept: list[str] = []
    for item in (v.strip() for v in vocabulary):
        if not item:
            continue
        candidate = "، ".join(kept + [item])
        if count_tokens(candidate) > max_tokens:
            break
        kept.append(item)
    return "، ".join(kept) if kept else None
