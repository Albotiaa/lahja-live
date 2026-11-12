"""Repetition-loop guard.

Whisper sometimes falls into a loop and repeats a short phrase until the token
cap ("ال ال ال ...", "الله يلا الله يلا ..."). On the dialect checkpoint these
loops caused 17% of the character errors on the Gulf (SADA) test set and 12%
on the Egyptian set (docs/ISSUES.md I-06).

Rule, fixed a priori: an n-gram (n = 1 to 4 words) repeated more than
`max_repeats` times in a row is cut to `max_repeats` copies. Natural speech
repeats words two or three times ("كمل كمل", "لا لا لا") but practically never
four or more, so the default is 3.
"""
from __future__ import annotations

from lahja.delivery.normalise import for_scoring
from lahja.words import Word


def collapse_loops(words: list[Word], max_repeats: int = 3, max_n: int = 4) -> list[Word]:
    keys = [for_scoring(w.text) for w in words]
    keep = [True] * len(words)
    i = 0
    while i < len(words):
        cut = False
        for n in range(1, max_n + 1):
            gram = keys[i:i + n]
            if len(gram) < n or not all(gram):
                break
            reps = 1
            while keys[i + reps * n: i + (reps + 1) * n] == gram:
                reps += 1
            if reps > max_repeats:
                for j in range(i + max_repeats * n, i + reps * n):
                    keep[j] = False
                i += reps * n
                cut = True
                break
        if not cut:
            i += 1
    return [w for w, k in zip(words, keep) if k]
