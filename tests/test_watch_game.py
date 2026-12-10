"""watch_game.py: a flaky or broken site is never reported as a change to the game."""
import json, os, sys

import pytest
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import watch_game as W  # noqa: E402

HOME = open(os.path.join(ROOT, "tests", "fixtures", "home_with_yesterday.html"), encoding="utf-8").read()
if "/static/" not in HOME:          # the saved page has its script tags stripped: put the game's back
    HOME = HOME.replace("</body>", '<script src="/static/semantle.js"></script></body>', 1)
JS = 'fetch("/api/distance"); fetch("/api/clue"); headers: {"X-SH-Version": "2023-09-10"}'


class Reply:
    def __init__(self, code, text=""):
        self.status_code, self.text = code, text


class FakeSession:
    """Serves the given replies in order for each address; an exception in the list is raised."""
    def __init__(self, plan):
        self.plan, self.headers, self.calls = {k: list(v) for k, v in plan.items()}, {}, []

    def get(self, url, timeout=None):
        self.calls.append(url)
        r = self.plan[url.split(W.BASE, 1)[1]].pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch, tmp_path):
    monkeypatch.setattr(W.time, "sleep", lambda s: None)
    monkeypatch.setattr(W, "FILE", str(tmp_path / "fp.json"))


def scripts_in_home():
    import re
    return re.findall(r'<script[^>]+src="(/static/[^"?]+)', HOME)


def plan(home_replies, n=1):
    p = {"/": home_replies}
    for src in scripts_in_home():
        p[src] = [Reply(200, JS)] * n
    return p


def run(monkeypatch, session):
    monkeypatch.setattr(W.requests, "Session", lambda: session)
    with pytest.raises(SystemExit) as ex:
        W.main(); raise SystemExit(0)
    return ex.value.code


def test_retries_then_reads_the_page(monkeypatch):
    s = FakeSession(plan([requests.ConnectionError(), Reply(503), Reply(200, HOME)]))
    assert run(monkeypatch, s) == 0          # first run records the fingerprint
    fp = json.load(open(W.FILE))
    assert fp["page_has_puzzle_number"] and "/api/distance" in fp["api_paths"]


def test_unreachable_site_is_not_a_change(monkeypatch, capsys):
    json.dump({"scripts": []}, open(W.FILE, "w"))
    s = FakeSession(plan([Reply(502)] * W.TRIES))
    assert run(monkeypatch, s) == 2
    assert "Could not read" in capsys.readouterr().out


def test_error_page_is_never_compared(monkeypatch):
    json.dump({"scripts": []}, open(W.FILE, "w"))
    s = FakeSession(plan([Reply(404, "<html>Not found</html>")]))
    assert run(monkeypatch, s) == 2                               # 404: no retries, nothing compared
    assert len(s.calls) == 1


def test_passing_glitch_is_not_reported(monkeypatch):
    s = FakeSession(plan([Reply(200, HOME)]))
    assert run(monkeypatch, s) == 0                               # record the normal state
    s = FakeSession(plan([Reply(200, "<html>half-deployed page</html>"), Reply(200, HOME)]))
    assert run(monkeypatch, s) == 0                               # different once, same on the re-check


def test_lasting_change_is_reported(monkeypatch, capsys):
    s = FakeSession(plan([Reply(200, HOME)]))
    run(monkeypatch, s)
    s = FakeSession(plan([Reply(200, "<html>new game</html>")] * 2))
    assert run(monkeypatch, s) == 1
    assert "The game has changed" in capsys.readouterr().out
