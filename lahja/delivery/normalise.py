"""Arabic text normalisation for display and for scoring.

Report Section 4.5 (scoring): remove diacritics, tatweel and punctuation;
unify alef forms, alef maqsura and ta marbuta; map Eastern Arabic digits to
Western; keep Latin words (lower-cased).

Report Section 3.2.2 step 3 (display): remove diacritics and tatweel and unify
alef forms. Alef maqsura and ta marbuta are unified only for scoring, never on
screen, because they change how a word reads.
"""
from __future__ import annotations

import re
import unicodedata

# Harakat, tanween, shadda, sukun, superscript alef, Quranic marks.
_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_TATWEEL = "ـ"
_ALEF_FORMS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"})
_SCORING_ONLY = str.maketrans({"ى": "ي", "ة": "ه"})  # ى→ي, ة→ه
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# Any punctuation or symbol (Unicode categories P* and S*), which covers ، ؛ ؟ « » and Latin marks.
_SPACES = re.compile(r"\s+")
# Bidi control characters that must never reach the scorer.
_BIDI_CONTROLS = re.compile(r"[‎‏‪-‮⁦-⁩]")


def _strip_punctuation(text: str) -> str:
    return "".join(
        " " if unicodedata.category(ch)[0] in ("P", "S") else ch for ch in text
    )


def for_display(text: str) -> str:
    text = _DIACRITICS.sub("", text).replace(_TATWEEL, "")
    text = text.translate(_ALEF_FORMS)
    return _SPACES.sub(" ", text).strip()


def for_scoring(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = _BIDI_CONTROLS.sub("", text)
    text = _DIACRITICS.sub("", text).replace(_TATWEEL, "")
    text = text.translate(_ALEF_FORMS).translate(_SCORING_ONLY).translate(_DIGITS)
    text = _strip_punctuation(text).lower()
    return _SPACES.sub(" ", text).strip()


_LATIN = re.compile(r"[A-Za-z]")


def is_latin(word: str) -> bool:
    """A word that should run left to right: it contains Latin letters."""
    return bool(_LATIN.search(word))


FSI, PDI = "⁨", "⁩"


def isolate_latin_runs(words: list[str]) -> str:
    """Join words into one line, wrapping each run of consecutive Latin words
    in a single FSI ... PDI pair (Unicode UAX #9).

    Isolating each Latin word on its own would reverse multi-word names inside
    a right-to-left line ("Call of Duty" would read "Duty of Call"), so the
    isolate has to span the whole run.
    """
    out: list[str] = []
    run: list[str] = []
    for w in words:
        if is_latin(w):
            run.append(w)
            continue
        if run:
            out.append(FSI + " ".join(run) + PDI)
            run = []
        out.append(w)
    if run:
        out.append(FSI + " ".join(run) + PDI)
    return " ".join(out)
