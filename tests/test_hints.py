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
    "רקדן": {"ריקוד": 0.65, "רוקד": 0.56, "מחול": 0.62, "מקצוע": 0.30},
    "ממלכה": {"מלך": 0.51, "מלוכה": 0.59, "מונרכיה": 0.55, "מדינה": 0.35},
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
    # words the answer is built from, prefixed too (#1763 and #1769 showed them)
    ("רקדן", "מקצוע הריקוד, אדם שרוקד, מחול", ["הריקוד", "שרוקד"], ["מקצוע", "מחול"]),
    ("ממלכה", "מונרכיה, שלטון־המלך, משושלת מלוכה, מדינה", ["המלך", "מלוכה"], ["מונרכיה", "מדינה", "משושלת"]),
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


def test_the_real_word_model_hides_the_words_an_answer_is_built_from(model):
    """With the word model itself as judge, as in the nightly run."""
    words, vecs, _, _ = model
    idx = {w: i for i, w in enumerate(words)}
    for word, text in [("רקדן", "מקצוע הריקוד"), ("ממלכה", "שושלת מלוכה")]:
        assert "___" in hints.mask(text, word, lambda t: float(vecs[idx[t]] @ vecs[idx[word]]) if t in idx else None)


class FakeWiki:
    """Wiktionary and Wikipedia with only the given pages."""
    def __init__(self, wikt, links=(), articles=None):
        self.wikt, self.links, self.articles, self.headers = wikt, links, articles or {}, {}

    def get(self, url, params=None, timeout=None):
        params, data, code = params or {}, {}, 200
        if url == hints.WIKT and params["action"] == "parse":
            data = {"parse": {"wikitext": self.wikt[params["page"]]}} if params["page"] in self.wikt else {"error": {}}
        elif url == hints.WIKT:
            data = {"query": {"backlinks": [{"title": t} for t in self.links], "search": []}}
        elif url == hints.WIKI_API:
            data = {"query": {"search": [{"title": t} for t in self.articles]}}
        else:
            import urllib.parse
            data = self.articles.get(urllib.parse.unquote(url[len(hints.WIKI_SUMMARY):]))
            code = 200 if data else 404

        class R:
            status_code, ok = code, code == 200
            json = staticmethod(lambda: data)
        return R


VERB = "==נָע==\n{{ניתוח דקדוקי לפועל|\n|כתיב מלא= נע\n|בניין= קל\n}}\n# עבר ממקום למקום במרחב.\n#:* דוגמה\n"
LEFT = "==נָטַשׁ==\n{{ניתוח דקדוקי לפועל|\n|בניין= קל\n}}\n# עזב, הפקיר, זנח.\n===נגזרות===\n* [[נטוש]]\n* [[נטישה]]\n===תרגום===\n* אנגלית\n"


def test_an_infinitive_is_explained_by_its_verb():
    out = hints.clues_for("לנוע", FakeWiki({"נע": VERB}))
    assert [(c["kind"], c["he"]) for c in out] == [("pos", "פועל"), ("definition", "עבר ממקום למקום במרחב.")]
    assert out[1]["src"].endswith("%D7%A0%D7%A2")                   # credited to the page it came from


def test_a_verbal_noun_is_explained_by_the_verb_that_lists_it():
    pages = {"נטש": LEFT, "עריק": "==עָרִיק==\n# אדם שעזב.\n===נגזרות===\n* [[נטישה]]\n"}
    out = hints.clues_for("נטישה", FakeWiki(pages, links=["עריק", "חרדת נטישה", "נטש"]))
    assert [c["he"] for c in out] == ["עזב, הפקיר, זנח."]          # not עריק: another root


def test_an_unlisted_word_gets_no_hint():
    assert hints.clues_for("נטיעה", FakeWiki({"נטש": LEFT}, links=["נטש"])) == []


def test_the_model_picks_the_meaning():
    page = "==צָד==\n# תפס בעל חיים.\n\n==צַד==\n{{ניתוח דקדוקי|\n|חלק דיבר=שם־עצם\n}}\n# כיוון, קצה, עבר.\n"
    near = {"כיוון": 0.6, "קצה": 0.55, "עבר": 0.4, "תפס": 0.2, "בעל": 0.1, "חיים": 0.1}.get
    assert [c["he"] for c in hints.clues_for("צד", FakeWiki({"צד": page}), near)][-1] == "כיוון, קצה, עבר."
    assert [c["he"] for c in hints.clues_for("צד", FakeWiki({"צד": page}))] == ["תפס בעל חיים."]   # no model: the first


def test_a_special_meaning_gives_way_to_the_base_form():
    art = {"נסיגה (אדריכלות)": {"description": "פסיעה לתוך מישור הקיר", "extract": "נסיגה היא פסיעה לתוך מישור הקיר."}}
    pages = {"הסיג": "==הִסִּיג==\n# הזיז לאחור, דחה אחורנית.\n===נגזרות===\n* [[נסיגה]]\n"}
    sim = {"פסיעה": 0.4, "מישור": 0.2, "הקיר": 0.1, "קיר": 0.1, "לאחור": 0.5, "אחורנית": 0.5, "דחה": 0.3}.get
    assert [c["he"] for c in hints.clues_for("נסיגה", FakeWiki(pages, ["הסיג"], art), sim)] == ["הזיז לאחור, דחה אחורנית."]
    assert len(hints.clues_for("נסיגה", FakeWiki({}, [], art), sim)) == 2       # nothing better: the article stays
