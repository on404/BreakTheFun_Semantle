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


# similarities measured on the word model (hebrew-w2v), fixed here so the test needs no model
SIMS = {
    "ספר": {"ספרד": 0.14, "מספר": 0.35, "ספרים": 0.54, "סופר": 0.36},
    "עימות": {"התעמת": 0.66, "מתעמת": 0.54, "עימותים": 0.78, "ויכוח": 0.75},
    "חקירה": {"נחקר": 0.58, "חוקר": 0.38, "חקירות": 0.78, "משטרה": 0.67},
    "הרצאה": {"מרצה": 0.49, "הרצאות": 0.72, "שיעור": 0.29},
    "אופניים": {"אופני": 0.75, "רכיבה": 0.82},
    "שמש": {"שימוש": 0.10, "השמש": 0.66},
    "יהלום": {"יהלומן": 0.32, "אבן": 0.36},
}


def judged(word, text):
    return hints.mask(text, word, lambda t: SIMS[word].get(t))


@pytest.mark.parametrize("word,text,gone,kept", [
    ("עימות", "התעמת, מתעמת, עימותים, ויכוח", ["התעמת", "מתעמת", "עימותים"], ["ויכוח"]),
    ("חקירה", "נחקר, חוקר, חקירות, משטרה", ["נחקר", "חוקר", "חקירות"], ["משטרה"]),
    ("הרצאה", "על ידי מרצה, הרצאות, שיעור", ["מרצה", "הרצאות"], ["שיעור"]),
    ("אופניים", "דו־אופני הרים, רכיבה", ["אופני"], ["רכיבה", "הרים"]),
    ("ספר", "ספרד, ספרים", ["ספרים"], ["ספרד"]),
    ("שמש", "שימוש, השמש", ["השמש"], ["שימוש"]),
    ("יהלום", "יהלומן, אבן", ["יהלומן"], ["אבן"]),
])
def test_the_word_model_settles_close_calls(word, text, gone, kept):
    """Same-root relatives are hidden even when spelling rules miss them; unrelated look-alikes come
    back; synonyms (good hints) stay; a word holding the whole answer stays hidden."""
    out = judged(word, text)
    for g in gone:
        assert g not in out.replace("___", " "), f"{g!r} still visible in {out!r}"
    for k in kept:
        assert k in out, f"{k!r} was hidden: {out!r}"


def test_without_the_model_the_rules_still_work():
    assert hints.mask("ספרים", "ספר", None) == "___"
