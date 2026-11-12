"""Evaluation metrics: CER/WER, caption latency and stability.

Definitions used in the report (Sections 1.2.2 and 3.1.2):

* CER/WER: corpus-level edit distance after `for_scoring` normalisation,
  divided by reference length. CER counts characters including spaces
  (the jiwer convention).
* Draft latency (PR-01) of a reference word = time the matching caption word
  first appeared on the overlay and stayed there until it was committed,
  minus the reference end time of the spoken word.
* Commit latency (PR-02) = time the matching word was committed minus the
  reference end time.
* Rewritten words (PR-04) = displayed draft words that were later removed or
  replaced, divided by all words that appeared on the overlay.

Caption words are matched to reference words by Levenshtein alignment over
normalised words; equal and substituted pairs are kept, insertions and
deletions have no latency.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from rapidfuzz.distance import Levenshtein

from lahja.delivery.normalise import for_scoring


# ---------------------------------------------------------------- accuracy

@dataclass
class ErrorCounts:
    char_edits: int = 0
    char_ref: int = 0
    word_edits: int = 0
    word_ref: int = 0
    utterances: int = 0

    def add(self, ref: str, hyp: str) -> None:
        r, h = for_scoring(ref), for_scoring(hyp)
        self.char_edits += Levenshtein.distance(r, h)
        self.char_ref += len(r)
        rw, hw = r.split(), h.split()
        self.word_edits += Levenshtein.distance(rw, hw)
        self.word_ref += len(rw)
        self.utterances += 1

    @property
    def cer(self) -> float:
        return self.char_edits / self.char_ref if self.char_ref else float("nan")

    @property
    def wer(self) -> float:
        return self.word_edits / self.word_ref if self.word_ref else float("nan")


def utterance_cer(ref: str, hyp: str) -> tuple[int, int]:
    r, h = for_scoring(ref), for_scoring(hyp)
    return Levenshtein.distance(r, h), len(r)


# ---------------------------------------------------------- display timeline

@dataclass
class Update:
    """One caption update as received by an overlay client.

    `t` is seconds since the start of the stream's audio (the capture clock),
    `commit` the words newly committed in this update and `drafts` the full
    current draft tail.
    """
    t: float
    commit: list[str]
    drafts: list[str]


@dataclass
class Timeline:
    final: list[str] = field(default_factory=list)
    first_shown: list[float] = field(default_factory=list)
    committed_at: list[float] = field(default_factory=list)
    appeared: int = 0
    retracted: int = 0
    churn: list = field(default_factory=list)   # (t, appeared, retracted) per update, for block attribution

    @property
    def rewrite_share(self) -> float:
        return self.retracted / self.appeared if self.appeared else 0.0


def replay_timeline(updates: list[Update]) -> Timeline:
    """Track every displayed word from first appearance to commit.

    Each displayed word carries the time it first appeared. When the draft
    tail changes, the old and new tails are aligned word by word; words that
    survive keep their first-appearance time, words that vanish count as
    retracted, and new words start a new first-appearance time.
    """
    tl = Timeline()
    committed_words: list[str] = []
    committed_shown: list[float] = []
    tail: list[tuple[str, float]] = []  # (word, first shown) for drafts

    for u in sorted(updates, key=lambda u: u.t):
        new_tail_words = list(u.commit) + list(u.drafts)
        old_keys = [for_scoring(w) for w, _ in tail]
        new_keys = [for_scoring(w) for w in new_tail_words]
        shown = [u.t] * len(new_tail_words)
        matched = 0
        sm = SequenceMatcher(a=old_keys, b=new_keys, autojunk=False)
        for block in sm.get_matching_blocks():
            for i in range(block.size):
                shown[block.b + i] = tail[block.a + i][1]
            matched += block.size
        tl.retracted += len(tail) - matched
        tl.appeared += len(new_tail_words) - matched
        tl.churn.append((u.t, len(new_tail_words) - matched, len(tail) - matched))
        n_commit = len(u.commit)
        committed_words.extend(new_tail_words[:n_commit])
        committed_shown.extend(shown[:n_commit])
        tl.committed_at.extend([u.t] * n_commit)
        tail = list(zip(new_tail_words[n_commit:], shown[n_commit:]))

    tl.final = committed_words
    tl.first_shown = committed_shown
    return tl


@dataclass
class LatencyResult:
    draft: list[float]
    commit: list[float]
    matched: int
    ref_words: int
    ref_idx: list[int] = field(default_factory=list)   # reference word index of each latency value

    def summary(self) -> dict:
        def stats(xs: list[float]) -> dict:
            if not xs:
                return {"n": 0}
            xs = sorted(xs)
            return {
                "n": len(xs),
                "median": statistics.median(xs),
                "p95": xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))],
                "mean": statistics.fmean(xs),
            }
        return {
            "draft": stats(self.draft),
            "commit": stats(self.commit),
            "matched_words": self.matched,
            "reference_words": self.ref_words,
        }


def word_latency(tl: Timeline, ref_words: list[str], ref_ends: list[float],
                 ref_ok: list[bool] | None = None) -> LatencyResult:
    """Latency per reference word that has a matching committed caption word.

    `ref_ok` marks reference words whose forced-aligned time is trusted; the
    others still take part in matching (so the alignment stays anchored) but
    contribute no latency value and do not count as reference words.
    """
    if len(ref_words) != len(ref_ends) or (ref_ok is not None and len(ref_ok) != len(ref_words)):
        raise ValueError("ref_words, ref_ends and ref_ok differ in length")
    ok = ref_ok if ref_ok is not None else [True] * len(ref_words)
    hyp_keys = [for_scoring(w) for w in tl.final]
    ref_keys = [for_scoring(w) for w in ref_words]
    draft, commit, idx = [], [], []
    for op in Levenshtein.opcodes(ref_keys, hyp_keys):
        if op.tag not in ("equal", "replace"):
            continue
        n = min(op.src_end - op.src_start, op.dest_end - op.dest_start)
        for i in range(n):
            r, h = op.src_start + i, op.dest_start + i
            if not ok[r]:
                continue
            draft.append(tl.first_shown[h] - ref_ends[r])
            commit.append(tl.committed_at[h] - ref_ends[r])
            idx.append(r)
    return LatencyResult(draft, commit, len(draft), sum(ok), idx)
