from lahja.engine.loopguard import collapse_loops
from lahja.words import Word


def ws(text):
    return [Word(t, i * 0.3, i * 0.3 + 0.25, 0.9) for i, t in enumerate(text.split())]


def texts(words):
    return " ".join(w.text for w in words)


def test_single_word_loop_is_cut_to_three():
    assert texts(collapse_loops(ws("مع ال ال ال ال ال ال ال"))) == "مع ال ال ال"


def test_two_word_loop_is_cut():
    out = collapse_loops(ws("ولا سلم عليك الله يلا الله يلا الله يلا الله يلا الله يلا"))
    assert texts(out) == "ولا سلم عليك الله يلا الله يلا الله يلا"


def test_natural_repetition_is_kept():
    for s in ["كمل كمل", "لا لا لا والله", "هلا هلا هلا بالشباب"]:
        assert texts(collapse_loops(ws(s))) == s


def test_words_after_a_loop_survive():
    assert texts(collapse_loops(ws("هل هل هل هل هل يا شباب"))) == "هل هل هل يا شباب"


def test_spelling_variants_count_as_repeats():
    assert texts(collapse_loops(ws("الى إلى الي إلى الى"))) == "الى إلى الي"
