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
    c = cleaner(tmp_path, blocklist="# comment\nاشتركوا في القناة\n", blocklist_mode="phrase")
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


def test_blocklisted_phrase_split_across_commit_and_drafts_is_caught(tmp_path):
    c = cleaner(tmp_path, blocklist="اشتركوا في القناة\n", blocklist_mode="phrase")
    commit, drafts = c.clean_update([w("هلا"), w("اشتركوا"), w("في")], [w("القناة")])
    assert [x.text for x in commit] == ["هلا"] and drafts == []


def test_blocklisted_phrase_split_across_updates_hides_the_rest(tmp_path):
    c = cleaner(tmp_path, blocklist="اشتركوا في القناة\n", blocklist_mode="phrase")
    c.clean_update([w("اشتركوا")], [])            # already on screen, cannot be taken back
    commit, _ = c.clean_update([w("في"), w("القناة"), w("يا")], [])
    assert [x.text for x in commit] == ["يا"]


def test_draft_drops_are_not_counted(tmp_path):
    c = cleaner(tmp_path, min_word_prob=0.5)
    for _ in range(4):
        c.clean_update([], [w("مم", 0.2)])
    c.clean_update([w("مم", 0.2)], [])
    assert c.dropped["low_prob"] == 1


def test_missing_list_file_is_an_error(tmp_path):
    import pytest
    cfg = copy.deepcopy(C.load())
    cfg["cleaner"]["blocklist"] = str(tmp_path / "nope.txt")
    with pytest.raises(FileNotFoundError):
        Cleaner(cfg)


def test_utterance_mode_drops_a_listed_phrase_only_as_a_whole_utterance(tmp_path):
    c = cleaner(tmp_path, blocklist="شنو\n", blocklist_mode="utterance")
    # A phantom: the whole utterance is "شنو؟", shown neither as draft nor commit.
    assert c.clean_update([], [w("شنو؟")]) == ([], [])
    assert c.clean_update([w("شنو؟")], [], final=True) == ([], [])
    assert c.dropped["blocklist"] == 1
    # Real speech starting with the same word: held while ambiguous, then released.
    commit, drafts = c.clean_update([w("شنو")], [])
    assert commit == [] and drafts == []
    commit, drafts = c.clean_update([w("تبي")], [w("اليوم")])
    assert [x.text for x in commit] == ["شنو", "تبي"] and [x.text for x in drafts] == ["اليوم"]
    c.clean_update([w("اليوم")], [], final=True)
    # Inside a sentence it is never touched.
    commit, _ = c.clean_update([w("قلت"), w("شنو"), w("صار")], [], final=True)
    assert [x.text for x in commit] == ["قلت", "شنو", "صار"]


def test_punctuation_alone_is_never_a_caption(tmp_path):
    # I-20: a lone "." was shown as a phantom caption on non-speech audio
    c = cleaner(tmp_path)
    commit, drafts = c.clean_update([w(".")], [w("؟")], final=False)
    assert commit == [] and drafts == []
    assert c.dropped["punctuation"] == 1          # counted on committed words only
    shown = c.clean([w("شنو؟"), w("."), w("طيب")])
    assert [x.text for x in shown] == ["شنو؟", "طيب"]
