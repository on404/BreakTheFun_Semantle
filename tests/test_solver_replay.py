"""Replay archived days offline: the game's own recorded numbers where the archive has them (home-page
hints, the scores of the guesses the solver made that night), the word model plus realistic noise for
any other guess. The solver must find each word again, without touching the live game."""
import numpy as np
import pytest

import semantle_solver as S


def replay_oracle(entry, words, vecs, idx, rng, noise=2.56, distort=None):   # 2.56: the measured model gap
    secret = idx[entry["word"]]
    V = vecs if distort is None else distort
    sims = 100.0 * (V @ V[secret])
    order = np.argsort(-sims)
    rank = {int(i): 999 - k for k, i in enumerate(order[1:1000])}
    recorded = {w: (s, r) for w, s, r in entry.get("path") or [] if distort is None}
    asked = []

    def guess(word):
        asked.append(word)
        if word == entry["word"]:
            return 100.0, 1000
        if word in recorded:
            s, r = recorded[word]
            return float(s), int(r) if r and r > 0 else 0
        i = idx.get(word)
        if i is None:
            return None
        return round(float(sims[i] + rng.normal(0, noise)), 2), rank.get(i, 0)
    return guess, asked


def days(answers, n):
    return [e for e in answers if e.get("word")][:n]


def solve_day(model, answers, e, seed):
    """The production setup: the game's secret pool, past answers left out, home-page hints if saved."""
    words, vecs, F, pool_n = model
    idx = {w: i for i, w in enumerate(words)}
    guess, asked = replay_oracle(e, words, vecs, idx, np.random.default_rng(seed))
    past = [x["word"] for x in answers if x.get("word") and x["date"] != e["date"]]
    solver = S.Solver(words, vecs, guess, verbose=False, pool_size=pool_n, past_answers=past)
    h = e.get("hints") or {}
    solver.set_hints(F, (h.get("closest1"), h.get("closest10"), h.get("closest1000")))
    return solver.run(max_guesses=60), len(asked)


def test_efficiency_does_not_regress(model, answers):
    """Average guesses over every archived day, replayed. Today about 6.5; a real regression shows."""
    counts = []
    for k, e in enumerate(days(answers, 50)):
        found, n = solve_day(model, answers, e, seed=k)
        assert found == e["word"]
        counts.append(n)
    assert sum(counts) / len(counts) <= 8.0, counts
    assert max(counts) <= 14, counts


@pytest.mark.parametrize("k", range(11))
def test_score_matching_finds_archived_words(model, answers, k):
    words, vecs, F, _ = model
    idx = {w: i for i, w in enumerate(words)}
    sample = days(answers, 11)
    if k >= len(sample):
        pytest.skip("fewer archived days")
    e = sample[k]
    rng = np.random.default_rng(k)
    guess, asked = replay_oracle(e, words, vecs, idx, rng)
    solver = S.Solver(words, vecs, guess, verbose=False)
    h = e.get("hints") or {}
    solver.set_hints(F, (h.get("closest1"), h.get("closest10"), h.get("closest1000")))   # some days lack them
    assert solver.run(max_guesses=60) == e["word"]
    assert len(asked) <= 40, f"{e['word']}: {len(asked)} guesses"


def test_incomplete_home_page_hints_are_ignored(model):
    words, vecs, F, _ = model
    solver = S.Solver(words, vecs, lambda w: (10.0, 0), verbose=False)
    solver.set_hints(F, (None, None, None))
    assert solver.fp_ll is None
    solver.set_hints(F, (72.7, float("nan"), 55.1))
    assert solver.fp_ll is None


@pytest.mark.parametrize("k", range(2))
def test_pattern_matching_fallback_when_scores_are_far_off(model, answers, k):
    """Scores from a noticeably different model (as if the game retrained): pattern matching must
    still get there."""
    words, vecs, _, _ = model
    idx = {w: i for i, w in enumerate(words)}
    e = days(answers, 2)[k]
    rng = np.random.default_rng(100 + k)
    other = vecs + rng.normal(0, 0.035, vecs.shape).astype(np.float32)
    other /= np.linalg.norm(other, axis=1, keepdims=True)
    guess, asked = replay_oracle(e, words, vecs, idx, rng, noise=1.0, distort=other)
    solver = S.Solver(words, vecs, guess, verbose=False)
    solver.force_pattern = True
    assert solver.run(max_guesses=400) == e["word"]


def test_burst_limiter_never_trips_the_games_rate_limit(monkeypatch):
    """A copy of the game's rule (fixed 20 s windows; request 11 in a window is refused; at a new window
    the count resets, or only halves if more than 7.5 were used), on a fake clock: 80 guesses in a row
    must all get through, and the first 10 must go out without waiting."""
    clock = {"t": 1_000_007.3}                       # not on a window edge
    monkeypatch.setattr(S.time, "time", lambda: clock["t"])
    monkeypatch.setattr(S.time, "sleep", lambda d: clock.__setitem__("t", clock["t"] + max(0.0, d)))
    server = {"frame": None, "count": 0}

    def serve():                                    # the game's own counting
        frame = int(clock["t"]) - int(clock["t"]) % 20
        if frame != server["frame"]:
            server["count"] = server["count"] // 2 if server["count"] > 7.5 else 0
            server["frame"] = frame
        server["count"] += 1
        return server["count"] <= 10

    lim, start, times = S.BurstLimiter(), clock["t"], []
    for _ in range(80):
        lim.wait()
        assert serve(), f"refused at request {len(times) + 1}"
        times.append(clock["t"])
        clock["t"] += 0.12                          # network round trip
    assert times[9] - start < 5, "the first ten guesses should go out back to back"
