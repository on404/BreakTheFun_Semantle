"""Reading the game's home page: today's puzzle number, yesterday's word, and the three closest-word
scores (worth about 3 guesses a night). The fixtures are rendered from the game's own template."""
import os

import semantle_solver as S

HERE = os.path.join(os.path.dirname(__file__), "fixtures")


class FakeResponse:
    def __init__(self, text):
        self.text = text


def read(name):
    api = S.SemantleAPI.__new__(S.SemantleAPI)
    page = open(os.path.join(HERE, name), encoding="utf-8").read()
    api._get = lambda url, **kw: FakeResponse(page)
    return api.page_hints()


def test_reads_everything_from_a_normal_day():
    h = read("home_with_yesterday.html")
    assert h["puzzle"] == 1755
    assert h["yesterday"] == "אחריות"
    assert (h["closest1"], h["closest10"], h["closest1000"]) == (72.73, 66.4, 55.08)


def test_reads_scores_without_yesterday_and_with_a_negative_one():
    h = read("home_first_day.html")
    assert h["puzzle"] == 1755 and "yesterday" not in h
    assert (h["closest1"], h["closest10"], h["closest1000"]) == (61.2, 48.05, -3.5)


def test_a_changed_page_gives_no_scores_rather_wrong_ones():
    api = S.SemantleAPI.__new__(S.SemantleAPI)
    api._get = lambda url, **kw: FakeResponse("<p>היום, חידה מספר <b id=\"puzzleNumber\">1755</b>.</p>")
    h = api.page_hints()
    assert h["puzzle"] == 1755 and "closest1" not in h
