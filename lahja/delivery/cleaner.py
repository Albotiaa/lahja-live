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

import re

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
        raise FileNotFoundError(f"cleaner list not found: {p}")
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


_HAS_WORD = re.compile(r"\w")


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
        self._tail: list[str] = []   # normalised keys of recently committed words (for phrase matching only)
        self._longest = max((len(p) for p in self.blocklist), default=0)
        # "utterance": a block-listed phrase is dropped only when it is the whole
        # utterance (the phantom captions on music were whole utterances such as
        # "شنو؟", a word that is real inside a sentence). "phrase": dropped
        # wherever it appears.
        self.mode = c.get("blocklist_mode", "utterance")
        self._utt: list[str] = []          # keys of words committed in the current utterance
        self._held: list[Word] = []        # committed words held back while the utterance could be a phantom

    def _is_profane(self, key: str) -> bool:
        if key in self.profanity:
            return True
        return any(key.startswith(p) and key[len(p):] in self.profanity for p in _CLITIC_PREFIXES)

    def _blocklist_mask(self, keys: list[str], prefix: int) -> list[bool]:
        """keep-flags for keys[prefix:]; keys[:prefix] is already-shown context
        that can complete a phrase but is never itself removed."""
        keep = [True] * len(keys)
        i = 0
        while i < len(keys):
            hit = next((len(p) for p in self.blocklist if tuple(keys[i:i + len(p)]) == p), 0)
            if hit and i + hit > prefix:
                for j in range(max(i, prefix), i + hit):
                    keep[j] = False
                i += hit
            else:
                i += 1
        return keep[prefix:]

    def _filter(self, words: list[Word], count: bool) -> list[Word]:
        kept = []
        for w in words:
            if not _HAS_WORD.search(w.text):
                # punctuation on its own (the backend merges punctuation into the previous word, so a
                # standalone mark has no word to attach to): never a caption (docs/ISSUES.md I-20)
                if count:
                    self.dropped["punctuation"] += 1
            elif w.prob < self.min_prob:
                if count:
                    self.dropped["low_prob"] += 1
            else:
                kept.append(w)
        return kept

    def _render(self, words: list[Word], count: bool) -> list[CleanWord]:
        out = []
        for w in words:
            text = for_display(w.text)
            if not text:
                continue
            if self.mask and self._is_profane(for_scoring(text)):
                text = "*" * len(text)
                if count:
                    self.dropped["masked"] += 1  # shown, but masked
            out.append(CleanWord(text, is_latin(text), w.start, w.end, w.prob))
        return out

    def _could_be_phantom(self, keys: list[str]) -> bool:
        """True while the utterance so far equals a block-listed phrase or the
        start of one."""
        k = tuple(keys)
        return bool(k) and any(p[:len(k)] == k for p in self.blocklist)

    def clean_update(self, commit: list[Word], drafts: list[Word], final: bool = False
                     ) -> tuple[list[CleanWord], list[CleanWord]]:
        if self.mode == "utterance":
            return self._clean_utterance(commit, drafts, final)
        return self._clean_phrase(commit, drafts)

    def _clean_utterance(self, commit: list[Word], drafts: list[Word], final: bool
                         ) -> tuple[list[CleanWord], list[CleanWord]]:
        c, d = self._filter(commit, True), self._filter(drafts, False)
        self._utt += [for_scoring(w.text) for w in c]
        hyp = self._utt + [for_scoring(w.text) for w in d]
        if self.blocklist and self._could_be_phantom(hyp):
            self._held += c
            show_c, show_d = [], []
            if final:
                self.dropped["blocklist"] += len(self._held)
                self._held = []
        else:
            show_c, show_d = self._held + c, d
            self._held = []
        if final:
            self._utt, self._held = [], []
        self._tail = (self._tail + [for_scoring(w.text) for w in commit])[-16:]
        return self._render(show_c, True), self._render(show_d, False)

    def _clean_phrase(self, commit: list[Word], drafts: list[Word]) -> tuple[list[CleanWord], list[CleanWord]]:
        """Clean one engine update. Block-listed phrases are matched across the
        commit/draft boundary and against the last few committed words, so a
        phrase split over two updates is still caught (the part already on
        screen cannot be taken back). Drops are counted on committed words only:
        drafts are re-sent on every pass."""
        c, d = self._filter(commit, True), self._filter(drafts, False)
        if self.blocklist:
            ctx = self._tail[-(self._longest - 1):] if self._longest > 1 else []
            keys = ctx + [for_scoring(w.text) for w in c + d]
            keep = self._blocklist_mask(keys, len(ctx))
            kc, kd = keep[:len(c)], keep[len(c):]
            self.dropped["blocklist"] += kc.count(False)
            c = [w for w, k in zip(c, kc) if k]
            d = [w for w, k in zip(d, kd) if k]
        self._tail = (self._tail + [for_scoring(w.text) for w in commit])[-16:]
        return self._render(c, True), self._render(d, False)

    def clean(self, words: list[Word]) -> list[CleanWord]:
        """Clean a list of committed words on their own (offline use and tests)."""
        return self.clean_update(words, [], final=True)[0]
