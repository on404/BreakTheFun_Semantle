"""The written hints must never show the answer, in any form."""
import pytest

import hints

CASES = [
    # word, text, forms that must disappear, words that must stay
    ("בית", "הבית הגדול, בבית ספר, לבתים, ביתו, בתי משפט, וכשבית נבנה", ["הבית", "בבית", "לבתים", "ביתו", "בתי", "וכשבית"], ["הגדול", "ספר", "משפט", "נבנה"]),
    ("עיר", "ערים גדולות והעיר העתיקה, עירוני ובעירה", ["ערים", "והעיר", "עירוני", "ובעירה"], ["גדולות", "העתיקה"]),
    ("ממשלה", "ממשלת ישראל והממשלה החדשה, ממשלות זרות", ["ממשלת", "והממשלה", "ממשלות"], ["ישראל", "החדשה", "זרות"]),
    ("ילד", "ילדים וילדה, הילדה, לילד ולילדיהם, בילדותו", ["ילדים", "וילדה", "הילדה", "לילד", "ולילדיהם", "בילדותו"], []),
    ("אחריות", "האחריות שלו, באחריות מלאה, ואחריותו", ["האחריות", "באחריות", "ואחריותו"], ["שלו", "מלאה"]),
    ("ספר", "ספרים, הספרייה והסופר; בספרו", ["ספרים", "בספרו"], []),
    ("יהלום", "יהלומים ויהלומי הכתר", ["יהלומים", "ויהלומי"], ["הכתר"]),
]


@pytest.mark.parametrize("word,text,gone,kept", CASES)
def test_mask_hides_the_word_in_every_form(word, text, gone, kept):
    out = hints.mask(text, word)
    for g in gone:
        assert g not in out.replace("___", " "), f"{g!r} still visible in {out!r}"
    for k in kept:
        assert k in out, f"{k!r} was hidden too: {out!r}"


def test_mask_leaves_unrelated_words():
    assert hints.mask("בתוך הביטוי בתור", "בית") == "בתוך הביטוי בתור"
    assert hints.mask("עירית עור", "עיר") .count("___") <= 1   # עירית may go; עור must stay
    assert "עור" in hints.mask("עירית עור", "עיר")


def test_plain_strips_wikitext_and_niqqud():
    assert hints.plain("'''בַּיִת''' הוא [[מבנה|מִבְנֶה]] {{ת|x}}<ref>y</ref>") == "בית הוא מבנה"
    assert hints.plain("שֵׁם־עֶצֶם") == "שם־עצם"          # the maqaf stays


def test_recorded_hints_never_contain_the_answer(answers):
    for e in answers:
        for c in e.get("clues") or []:
            assert hints.mask(c["he"], e["word"]) == c["he"], f"{e['date']}: a saved hint still shows the word"
