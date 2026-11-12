import pytest

from eval.metrics import ErrorCounts, Update, replay_timeline, word_latency


def test_error_counts_after_normalisation():
    ec = ErrorCounts()
    ec.add("أريد ألعب", "اريد العب")  # identical after normalisation
    assert ec.cer == 0.0 and ec.wer == 0.0
    ec.add("كمل كمل", "كمل")
    assert ec.word_edits == 1 and ec.word_ref == 4


def test_timeline_keeps_first_appearance_of_surviving_drafts():
    updates = [
        Update(1.0, [], ["والله", "اليوم"]),
        Update(1.5, [], ["والله", "اليوم", "الغيم"]),
        Update(2.0, ["والله", "اليوم"], ["بنختم"]),  # "الغيم" replaced
        Update(2.5, ["بنختم"], []),
    ]
    tl = replay_timeline(updates)
    assert tl.final == ["والله", "اليوم", "بنختم"]
    assert tl.first_shown == [1.0, 1.0, 2.0]
    assert tl.committed_at == [2.0, 2.0, 2.5]
    assert tl.appeared == 4  # والله, اليوم, الغيم, بنختم
    assert tl.retracted == 1  # الغيم
    assert tl.rewrite_share == pytest.approx(0.25)


def test_word_latency_matches_reference_words():
    updates = [
        Update(1.0, [], ["والله", "اليوم"]),
        Update(2.0, ["والله", "اليوم"], []),
    ]
    tl = replay_timeline(updates)
    res = word_latency(tl, ["والله", "اليوم", "بنختم"], [0.4, 0.8, 1.2])
    assert res.matched == 2
    assert res.draft == pytest.approx([0.6, 0.2])
    assert res.commit == pytest.approx([1.6, 1.2])


def test_untrusted_reference_words_give_no_latency_but_keep_alignment():
    updates = [Update(1.0, [], ["والله", "اليوم"]), Update(2.0, ["والله", "اليوم"], [])]
    tl = replay_timeline(updates)
    res = word_latency(tl, ["والله", "اليوم"], [0.4, 0.8], [True, False])
    assert res.draft == pytest.approx([0.6])
    assert res.ref_words == 1
