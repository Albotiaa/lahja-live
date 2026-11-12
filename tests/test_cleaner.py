import copy

from lahja import config as C
from lahja.delivery.cleaner import Cleaner
from lahja.words import Word


def cleaner(tmp_path, blocklist="", profanity="", **over):
    cfg = copy.deepcopy(C.load())
    bl, pr = tmp_path / "bl.txt", tmp_path / "pr.txt"
    bl.write_text(blocklist, encoding="utf-8")
    pr.write_text(profanity, encoding="utf-8")
    cfg["cleaner"].update({"blocklist": str(bl), "profanity_list": str(pr), **over})
    return Cleaner(cfg)


def w(text, p=0.9):
    return Word(text, 0.0, 0.1, p)


def test_low_probability_words_are_dropped_and_counted(tmp_path):
    c = cleaner(tmp_path, min_word_prob=0.5)
    out = c.clean([w("هلا", 0.9), w("والله", 0.2)])
    assert [x.text for x in out] == ["هلا"]
    assert c.dropped["low_prob"] == 1


def test_blocklisted_phrase_is_removed_in_any_spelling(tmp_path):
    c = cleaner(tmp_path, blocklist="# comment\nاشتركوا في القناة\n")
    out = c.clean([w("يا"), w("شباب"), w("اشتركوا"), w("فى"), w("القناة")])   # alef maqsura spelling
    assert [x.text for x in out] == ["يا", "شباب"]
    out = c.clean([w("يا"), w("اشترِكوا"), w("في"), w("القناه")])  # diacritic + ta marbuta
    assert [x.text for x in out] == ["يا"]
    out = c.clean([w("اشتركوا"), w("في"), w("الدوري")])   # partial match is kept
    assert [x.text for x in out] == ["اشتركوا", "في", "الدوري"]
    assert c.dropped["blocklist"] == 6


def test_display_normalisation_and_latin_marking(tmp_path):
    c = cleaner(tmp_path)
    out = c.clean([w("أُريدُ"), w("Fortnite")])
    assert [(x.text, x.latin) for x in out] == [("اريد", False), ("Fortnite", True)]


def test_profanity_mask_only_when_enabled(tmp_path):
    c = cleaner(tmp_path, profanity="كلبه\n")
    assert c.clean([w("كلبة")])[0].text == "كلبة"
    c.mask = True
    assert c.clean([w("كلبة")])[0].text == "****"
    assert c.clean([w("وكلبة")])[0].text == "*****"   # with a clitic prefix
    assert c.clean([w("كلبات")])[0].text == "كلبات"   # different word, untouched
