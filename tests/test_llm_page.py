"""The "How AI works" page (llm.html): its numbers are the word model's own, and what its texts say
about the demos is what the demos show."""
import base64
import os
import re

import numpy as np

from conftest import ROOT

JS = open(os.path.join(ROOT, "site", "llm.js"), encoding="utf-8").read()
WORDS = {w: np.frombuffer(base64.b64decode(b), np.int8).astype(np.float64)
         for w, b in re.findall(r'^    "([א-ת]+)": \["[^"]*", "([^"]+)"\],$', JS, re.M)}
VEC = {w: v / np.linalg.norm(v) for w, v in WORDS.items()}


def score(a, b):
    a, b = (VEC[x] if isinstance(x, str) else x / np.linalg.norm(x) for x in (a, b))
    return 100 * float(a @ b)


def test_every_word_the_demos_use_has_its_numbers():
    demos = JS[JS.index("const PAIRS"):]
    assert len(WORDS) > 30 and all(len(v) == 100 for v in WORDS.values())
    assert set(re.findall(r'"([א-ת]+)"', demos)) <= set(WORDS)


def test_the_numbers_are_the_word_models(model):
    words, vecs, _, _ = model
    idx = {w: i for i, w in enumerate(words)}
    for w, v in WORDS.items():
        real = vecs[idx[w]]
        assert np.array_equal(np.round(real / (np.abs(real).max() / 127.0)), v), w


def test_the_sentences_end_as_the_texts_say():
    def order(k):
        frm, opts = re.findall(r'from: \[(.*?)\], options: \[(.*?)\]', JS)[k]
        frm, opts = (re.findall(r'"([^"]+)"', x) for x in (frm, opts))
        q = sum(VEC[w] for w in frm)
        return sorted(opts, key=lambda w: -score(q, w))
    assert set(order(0)[:2]) == {"תה", "קפה"}                # M17
    assert order(1)[0] == "שער"                               # M18
    assert order(2).index("כלב") < order(2).index("עכבר")     # M19: the miss


def test_the_words_around_it_settle_the_meaning():
    food, war = ("בצק", "לחמנייה", "עוגה"), ("חיילים", "מלחמה", "קרב")
    bake = VEC["לחם"] + (VEC["אופה"] + VEC["תנור"]) / 2
    fight = VEC["לחם"] + (VEC["חייל"] + VEC["אויב"]) / 2
    assert all(score(bake, w) > score("לחם", w) for w in food) and all(score(bake, w) < score("לחם", w) for w in war)
    assert all(score(fight, w) < score("לחם", w) for w in food) and all(score(fight, w) > score("לחם", w) for w in war)


def test_every_page_links_to_every_tab():
    for name in ("index.html", "calc.html", "stats.html", "llm.html", "privacy.html"):
        page = open(os.path.join(ROOT, "site", name), encoding="utf-8").read()
        nav = page[page.index('<nav class="tabs"'):page.index("</nav>")]
        assert re.findall(r'<a href="([^"]+)"', nav) == ["./", "calc.html", "stats.html", "llm.html"], name
