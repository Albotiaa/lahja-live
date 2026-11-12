from lahja.engine.policy import LocalAgreement
from lahja.words import Word


def ws(*items):
    """Build words from (text, start, end) with probability 0.9."""
    return [Word(t, s, e, 0.9) for t, s, e in items]


def texts(words):
    return [w.text for w in words]


def test_first_pass_commits_nothing():
    la = LocalAgreement()
    committed, drafts = la.update(ws(("والله", 0.0, 0.4), ("اليوم", 0.4, 0.8)))
    assert committed == []
    assert texts(drafts) == ["والله", "اليوم"]


def test_agreed_prefix_is_committed_and_rest_stays_draft():
    la = LocalAgreement()
    la.update(ws(("والله", 0.0, 0.4), ("اليوم", 0.4, 0.8), ("الغيم", 0.8, 1.2)))
    committed, drafts = la.update(
        ws(("والله", 0.0, 0.4), ("اليوم", 0.4, 0.8), ("بنختم", 0.8, 1.2), ("القيم", 1.2, 1.6))
    )
    assert texts(committed) == ["والله", "اليوم"]
    assert texts(drafts) == ["بنختم", "القيم"]


def test_committed_words_are_never_recommitted_or_rewritten():
    la = LocalAgreement()
    base = [("والله", 0.0, 0.4), ("اليوم", 0.4, 0.8)]
    la.update(ws(*base))
    la.update(ws(*base, ("بنختم", 0.8, 1.2)))
    # Third pass re-decodes the same buffer with a different first word.
    committed, drafts = la.update(ws(("والا", 0.0, 0.4), ("اليوم", 0.4, 0.8), ("بنختم", 0.8, 1.2)))
    assert texts(la.committed) == ["والله", "اليوم", "بنختم"]
    assert committed == [Word("بنختم", 0.8, 1.2, 0.9)]
    assert drafts == []


def test_agreement_ignores_diacritics_and_alef_forms():
    la = LocalAgreement()
    la.update(ws(("أريد", 0.0, 0.4), ("ألعب", 0.4, 0.8)))
    committed, _ = la.update(ws(("اريد", 0.0, 0.4), ("العب", 0.4, 0.8)))
    assert texts(committed) == ["اريد", "العب"]


def test_overlap_with_committed_tail_is_removed_even_if_times_drift():
    la = LocalAgreement()
    la.update(ws(("مع", 0.0, 0.3), ("الشباب", 0.3, 0.9)))
    la.update(ws(("مع", 0.0, 0.3), ("الشباب", 0.3, 0.9)))
    assert texts(la.committed) == ["مع", "الشباب"]
    # After a buffer trim, "الشباب" is decoded again with a later start time.
    _, drafts = la.update(ws(("الشباب", 0.95, 1.3), ("لا", 1.3, 1.5), ("تروحون", 1.5, 2.0)))
    assert texts(drafts) == ["لا", "تروحون"]


def test_flush_commits_pending_words():
    la = LocalAgreement()
    la.update(ws(("كمل", 0.0, 0.3), ("كمل", 0.3, 0.6)))
    flushed = la.flush()
    assert texts(flushed) == ["كمل", "كمل"]
    assert texts(la.committed) == ["كمل", "كمل"]


def test_local_agreement_three_needs_three_passes():
    la = LocalAgreement(n=3)
    h = ws(("هلا", 0.0, 0.3))
    assert la.update(h)[0] == []
    assert la.update(h)[0] == []
    assert texts(la.update(h)[0]) == ["هلا"]


def test_word_repeated_in_the_next_utterance_is_kept():
    la = LocalAgreement()
    la.update(ws(("تمام", 0.0, 0.4), ("شكرا", 0.4, 0.9)))
    la.flush()
    committed, drafts = la.update(ws(("شكرا", 5.0, 5.4), ("يا", 5.4, 5.6), ("شباب", 5.6, 6.0)))
    assert texts(drafts) == ["شكرا", "يا", "شباب"]


def test_word_repeated_later_in_the_same_utterance_is_kept():
    la = LocalAgreement()
    h = ws(("لا", 0.0, 0.3), ("لا", 0.9, 1.2), ("تروح", 1.2, 1.6))
    la.update(ws(("لا", 0.0, 0.3)))
    la.update(ws(("لا", 0.0, 0.3)))
    assert texts(la.committed) == ["لا"]
    _, drafts = la.update(h)
    assert texts(drafts) == ["لا", "تروح"]


def test_word_after_a_realigned_boundary_is_not_lost():
    la = LocalAgreement()
    la.update(ws(("أ", 0.5, 1.0), ("ب", 1.0, 1.3)))
    la.update(ws(("أ", 0.5, 1.0)))          # commits أ only
    assert texts(la.committed) == ["أ"]
    h = ws(("أ", 0.5, 0.88), ("ب", 0.88, 1.3), ("ج", 1.3, 1.6))
    la.update(h)
    committed, _ = la.update(h)
    assert texts(la.committed) == ["أ", "ب", "ج"]
