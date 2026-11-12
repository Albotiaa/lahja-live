from lahja.delivery.normalise import FSI, PDI, for_display, for_scoring, isolate_latin_runs


def test_scoring_removes_diacritics_tatweel_and_unifies_letters():
    assert for_scoring("أُرِيدُ") == "اريد"
    assert for_scoring("إلى") == "الي"
    assert for_scoring("مدرسة") == "مدرسه"
    assert for_scoring("جمـــيل") == "جميل"


def test_scoring_maps_digits_strips_punctuation_lowercases_latin():
    assert for_scoring("العب ٣ مرات، Call of Duty!") == "العب 3 مرات call of duty"
    assert for_scoring("وش اسم اللعبة؟") == "وش اسم اللعبه"


def test_scoring_ignores_bidi_controls():
    assert for_scoring(f"العب {FSI}Fortnite{PDI} الحين") == "العب fortnite الحين"


def test_display_keeps_ta_marbuta_and_alef_maqsura():
    assert for_display("مدرسةٌ إلى") == "مدرسة الى"


def test_latin_runs_are_isolated_as_one_unit():
    line = isolate_latin_runs(["نلعب", "Call", "of", "Duty", "اليوم"])
    assert line == f"نلعب {FSI}Call of Duty{PDI} اليوم"


def test_separate_latin_runs_get_separate_isolates():
    line = isolate_latin_runs(["GG", "والله", "ez"])
    assert line == f"{FSI}GG{PDI} والله {FSI}ez{PDI}"
