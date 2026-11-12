"""Commit policies: decide which decoded words are final.

LocalAgreement-n (Machacek et al. 2023, report ref [15]): a word is committed
once n consecutive decoding passes agree on it. With n = 2 the newly committed
words are the longest common prefix of the previous and the current
hypothesis beyond what is already committed (report Section 3.1.2):

    C <- C u LCP(H_{t-1} \\ C, H_t \\ C),   D_t = H_t \\ (C u LCP)

Words are compared after scoring normalisation, so a change in diacritics or
alef form does not block agreement; the text that is committed is the one
from the most recent pass.
"""
from __future__ import annotations

from collections import deque

from lahja.delivery.normalise import for_scoring
from lahja.words import Word

# A hypothesis word that starts this long before the end of the last
# committed word is treated as a re-decoding of committed audio.
_MAX_NGRAM_OVERLAP = 5
# A head word repeating the committed tail counts as a re-decoding only if it
# starts this close to the committed boundary; later repeats are real speech.
_OVERLAP_WINDOW_S = 0.3


def _key(w: Word) -> str:
    return for_scoring(w.text)


class LocalAgreement:
    def __init__(self, n: int = 2):
        if n < 2:
            raise ValueError("LocalAgreement needs n >= 2")
        self.n = n
        self.committed: list[Word] = []
        self._history: deque[list[Word]] = deque(maxlen=n - 1)
        self._fresh = True   # no committed audio in the current buffer (start, or just after a flush)

    @property
    def last_committed_end(self) -> float:
        return self.committed[-1].end if self.committed else 0.0

    def _uncommitted(self, hyp: list[Word]) -> list[Word]:
        """Drop the part of a hypothesis that re-decodes committed audio."""
        if not self.committed or self._fresh:
            # After a flush the next buffer holds only new audio (it starts at the
            # next VAD onset), so nothing in it can be a re-decoding.
            return list(hyp)
        # Word times are approximate: a word belongs to committed audio when its
        # midpoint lies before the committed boundary.
        boundary = self.last_committed_end
        new = [w for w in hyp if (w.start + w.end) / 2 > boundary]
        # Word times from Whisper are approximate, so a committed word can
        # reappear at the head of the new part. Remove the longest n-gram that
        # repeats the tail of the committed words.
        tail = [_key(w) for w in self.committed[-_MAX_NGRAM_OVERLAP:]]
        # Only words starting close to the boundary can be re-decodings; a word
        # repeated later ("لا ... لا") is real speech and must be kept.
        near = [w for w in new[:_MAX_NGRAM_OVERLAP] if w.start <= self.last_committed_end + _OVERLAP_WINDOW_S]
        head = [_key(w) for w in near]
        for size in range(min(len(tail), len(head)), 0, -1):
            if tail[-size:] == head[:size]:
                return new[size:]
        return new

    def update(self, hyp: list[Word]) -> tuple[list[Word], list[Word]]:
        """Feed one decoding pass. Returns (newly committed words, drafts)."""
        new = self._uncommitted(hyp)
        agreed = len(new)
        if len(self._history) < self.n - 1:
            agreed = 0
        for prev in self._history:
            k = 0
            while k < min(len(prev), agreed) and _key(prev[k]) == _key(new[k]):
                k += 1
            agreed = k
        newly = new[:agreed]
        drafts = new[agreed:]
        self.committed.extend(newly)
        if newly:
            self._fresh = False
        # Earlier hypotheses are re-based on the new committed boundary.
        self._history = deque(
            ([w for w in h[agreed:]] for h in self._history), maxlen=self.n - 1
        )
        self._history.append(drafts)
        return newly, drafts

    def flush(self, hyp: list[Word] | None = None) -> list[Word]:
        """Commit everything still pending, e.g. when the speaker pauses.

        If a final hypothesis is given it is used; otherwise the most recent
        drafts are committed.
        """
        pending = self._uncommitted(hyp) if hyp is not None else (
            list(self._history[-1]) if self._history else []
        )
        self.committed.extend(pending)
        self._history.clear()
        self._fresh = True
        return pending
