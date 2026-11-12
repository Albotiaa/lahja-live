"""Caption cleaner (FR-06): one rule, when unsure show nothing.

Steps, in the order of report Section 3.2.2:
1. drop a word whose probability is below `min_word_prob`;
2. drop any phrase on the hallucination block-list;
3. normalise spelling for display (diacritics, tatweel, alef forms);
4. mark Latin-script words so the overlay can isolate each run (bidi);
5. mask words on the profanity list when the streamer turns the mask on.

Every dropped word is counted by reason, so the evaluation can report how
many real words the filters cost on speech and how many phantom words they
stopped on non-speech.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from lahja.config import resolve_path
from lahja.delivery.normalise import for_display, for_scoring, is_latin
from lahja.words import Word

_CLITIC_PREFIXES = ("و", "ف", "يا")


def _read_list(path: str | Path | None) -> list[str]:
    if not path:
        return []
    p = resolve_path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


@dataclass
class CleanWord:
    text: str
    latin: bool
    start: float
    end: float
    prob: float

    def to_msg(self) -> dict:
        return {"text": self.text, "latin": self.latin, "start": round(self.start, 3),
                "end": round(self.end, 3), "prob": round(self.prob, 3)}


class Cleaner:
    def __init__(self, cfg: dict):
        c = cfg["cleaner"]
        self.min_prob = float(c.get("min_word_prob", 0.0))
        self.mask = bool(c.get("profanity_mask", False))
        self.blocklist = sorted(
            {tuple(for_scoring(p).split()) for p in _read_list(c.get("blocklist")) if for_scoring(p)},
            key=len, reverse=True,
        )
        self.profanity = {for_scoring(p) for p in _read_list(c.get("profanity_list"))}
        self.dropped: Counter[str] = Counter()

    def _is_profane(self, key: str) -> bool:
        if key in self.profanity:
            return True
        return any(key.startswith(p) and key[len(p):] in self.profanity for p in _CLITIC_PREFIXES)

    def _drop_blocklisted(self, words: list[Word]) -> list[Word]:
        if not self.blocklist:
            return words
        keys = [for_scoring(w.text) for w in words]
        keep = [True] * len(words)
        i = 0
        while i < len(words):
            hit = 0
            for phrase in self.blocklist:
                n = len(phrase)
                if tuple(keys[i:i + n]) == phrase:
                    hit = n
                    break
            if hit:
                for j in range(i, i + hit):
                    keep[j] = False
                self.dropped["blocklist"] += hit
                i += hit
            else:
                i += 1
        return [w for w, k in zip(words, keep) if k]

    def clean(self, words: list[Word]) -> list[CleanWord]:
        kept = []
        for w in words:
            if w.prob < self.min_prob:
                self.dropped["low_prob"] += 1
            else:
                kept.append(w)
        kept = self._drop_blocklisted(kept)
        out = []
        for w in kept:
            text = for_display(w.text)
            if not text:
                self.dropped["empty"] += 1
                continue
            if self.mask and self._is_profane(for_scoring(text)):
                text = "*" * len(text)
                self.dropped["masked"] += 1  # shown, but masked
            out.append(CleanWord(text, is_latin(text), w.start, w.end, w.prob))
        return out
