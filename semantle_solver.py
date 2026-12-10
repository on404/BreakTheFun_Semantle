#!/usr/bin/env python3
"""
Solver for Hebrew Semantle (https://semantle.ishefi.com/).

The secret word is NOT in the page: every guess is sent to the server
(GET /api/distance?word=...), which answers with
    similarity  -100..100   (100 = the secret)
    distance    rank in the top-1000 nearest words (1000 = the secret, -1/0 = outside)
The site's exact model file is private, but it was trained with a public
recipe (github.com/Iddoyadlin/hebrew-w2v), and a public model from that recipe
matches the site's scores to within ~2.5 points. The script downloads that
model (~72 MB) and, after each guess, works out which word best explains all
the scores so far (see the Solver class for how).

Setup:
    pip install numpy requests truststore

Run:
    python semantle_solver.py
Options: --fasttext to use fastText wiki.he.vec instead (~1 GB), or
--vectors path/to/file.vec for any other word2vec/fastText model.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from typing import Callable, Iterable, Optional

import numpy as np

BASE_URL = os.environ.get("SEMANTLE_URL", "https://semantle.ishefi.com").rstrip("/")
HEADERS = {
    "X-SH-Version": "2023-09-10",  # the same version header the game's own page sends
    # say who we are, so the game's author can see (and contact) who is calling
    "User-Agent": "BreakTheFun-Semantle/1.0 (+https://github.com/on404/BreakTheFun_Semantle)",
}
MAX_REFUSALS = 6         # stop after this many "too many requests" replies, to stay polite
MAX_UNKNOWN_STREAK = 8   # this many "unknown word" replies in a row means the API has changed


class GameChanged(RuntimeError):
    """The game's site or API no longer looks the way this script expects."""
FIRST_PUZZLE_DATE = dt.date(2022, 2, 21)  # puzzle #1 (FIRST_DATE in the site's common/consts.py)
HEB_WORD = re.compile(r"^[א-ת]{2,24}$")

# Varied starting words: different domains, so the first scores spread out.
SEEDS = [
    "בית", "מים", "אדם", "זמן", "מלחמה", "אהבה", "מדינה", "ספר", "חיה", "אוכל",
    "מוזיקה", "מחשב", "גוף", "צבע", "כסף", "דת", "ים", "עיר", "משחק", "מדע",
    "ללכת", "גדול", "יפה", "מהר",
]

Oracle = Callable[[str], Optional[tuple[float, int]]]


def _setup_console() -> bool:
    """UTF-8 output so Hebrew never crashes the Windows console; returns True if colours work."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if os.name == "nt":
        os.system("")  # turns on ANSI colour codes in the Windows console
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR")


COLOR = False


def c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if COLOR else text


# --------------------------------------------------------------------------- #
# Talking to the site
# --------------------------------------------------------------------------- #
class BurstLimiter:
    """
    Sends requests as fast as the game's rate limiter allows, and no faster.

    The server (app.py in github.com/ishefi/semantle-he) counts requests per IP
    in fixed 20-second windows of its clock (:00-:20, :20-:40, :40-:00) and
    refuses request number 11 in a window. At the first request of a new window
    the count resets to 0, unless more than 7.5 were used: then it only halves.
    This class keeps an exact copy of that count, so it can send guesses back to
    back: up to 10 in each of the first two windows (enough for most games),
    then 7 per window so the count keeps resetting to zero. The server's clock
    is read from the Date header of its responses, to know where windows start.
    """
    PERIOD, LIMIT, STEADY = 20, 10, 7

    def __init__(self) -> None:
        self.lo, self.hi = -1e9, 1e9   # bounds on (server clock - local clock)
        self.frame: Optional[int] = None
        self.used = 0                   # copy of the server's count for this IP
        self.windows = 0                # windows we have sent requests in
        self.cap_cut = 0                # lowered if the live server turns out stricter
        self.sent_at = 0.0

    def _offset(self) -> float:
        return 0.0 if self.lo < -1e8 else (self.lo + self.hi) / 2

    def _margin(self) -> float:
        # stay clear of window edges by the clock uncertainty plus network time
        unc = 1.0 if self.lo < -1e8 else max(0.0, (self.hi - self.lo) / 2)
        return 0.35 + unc

    def _plan(self, t: float) -> tuple[int, int]:
        """(window start, server count after one more request now)."""
        frame = int(t) - int(t) % self.PERIOD
        used = self.used
        if frame != self.frame:
            used = used // 2 if used > self.LIMIT * 0.75 else 0
        return frame, used + 1

    def wait(self) -> None:
        while True:
            t = time.time() + self._offset()
            frame, after = self._plan(t)
            cap = (self.LIMIT if self.windows < 2 else self.STEADY) - self.cap_cut
            pos, m = t - frame, self._margin()
            if pos < m:                       # too close to the start of a window
                time.sleep(m - pos + 0.01)
                continue
            if pos > self.PERIOD - m or after > max(cap, 1):
                time.sleep(self.PERIOD - pos + m + 0.01)   # wait for the next window
                continue
            if frame != self.frame:
                self.windows += 1
            self.frame, self.used = frame, after
            self.sent_at = time.time()
            return

    def observe(self, sent: float, received: float, date_header: Optional[str]) -> None:
        if not date_header:
            return
        from email.utils import parsedate_to_datetime

        try:
            server = parsedate_to_datetime(date_header).timestamp()  # whole seconds
        except Exception:
            return
        # the server's clock read [server, server + 1) at some moment between send and receive
        self.lo = max(self.lo, server - received)
        self.hi = min(self.hi, server + 1 - sent)
        if self.lo > self.hi:  # inconsistent (clock jumped): start over
            self.lo, self.hi = server - received, server + 1 - sent
        # re-file the last request under the window it really fell in on the server
        if self.frame is not None and self.sent_at:
            t = self.sent_at + self._offset()
            self.frame = int(t) - int(t) % self.PERIOD

    def refused(self) -> None:
        """Got a 429: the server's count is over the limit (refusals count too)."""
        self.used = self.LIMIT + 1
        self.cap_cut = min(self.cap_cut + 1, 5)


class SemantleAPI:
    def __init__(self, delay: float = 0.0):
        import requests

        try:
            # Use the operating system's trusted certificates (Windows/macOS store),
            # so antivirus HTTPS scanning or a company proxy doesn't break the connection.
            import truststore

            truststore.inject_into_ssl()
        except ImportError:
            pass
        self.s = requests.Session()
        self.s.headers.update(HEADERS)
        self.delay = delay  # 0 = burst as fast as the server's limit allows
        self.limiter = BurstLimiter()
        self._last = 0.0
        self.refusals = 0
        self.unknown_streak = 0

    def _get(self, url: str, **kw):
        if self.delay > 0:  # fixed spacing (3 s never trips the limit)
            gap = time.time() - self._last
            if gap < self.delay:
                time.sleep(self.delay - gap)
        else:
            self.limiter.wait()
        sent = time.time()
        r = self.s.get(url, timeout=20, **kw)
        self._last = received = time.time()
        self.limiter.observe(sent, received, r.headers.get("Date"))
        if r.status_code == 429:
            self.limiter.refused()
            self.refusals += 1
        return r

    def guess(self, word: str) -> Optional[tuple[float, int]]:
        """Return (similarity, rank) or None if the word is unknown to the game."""
        for attempt in range(8):
            try:
                r = self._get(f"{BASE_URL}/api/distance", params={"word": word})
            except Exception as e:  # network hiccup
                if "CERTIFICATE_VERIFY_FAILED" in str(e):
                    sys.exit(
                        "\nSSL certificate error: something on this computer (usually antivirus HTTPS\n"
                        "scanning or a company proxy) re-signs secure connections.\n"
                        "Fix:   pip install truststore     then run the script again."
                    )
                print(f"  ! network error ({e}); retrying", file=sys.stderr)
                time.sleep(3 * (attempt + 1))
                continue
            if r.status_code == 429:
                if self.refusals >= MAX_REFUSALS:
                    raise RuntimeError(f"The game refused {self.refusals} requests (rate limited); "
                                       "stopping to stay polite. A later run will try again.")
                wait = r.headers.get("Retry-After")
                wait = float(wait) if wait and wait.replace(".", "", 1).isdigit() else None
                print(f"  ! rate limited; waiting {f'{wait:.0f}s' if wait else 'for the next window'}", file=sys.stderr)
                if wait:
                    time.sleep(min(wait, 120))
                elif self.delay > 0:
                    time.sleep(10 * (attempt + 1))
                continue
            if r.status_code in (400, 404, 422):
                # 400 = "Word not found" in the game's model, 422 = rejected by its word regex
                self.unknown_streak += 1
                if self.unknown_streak >= MAX_UNKNOWN_STREAK:
                    raise GameChanged(f"{self.unknown_streak} words in a row came back unknown "
                                      f"(last reply {r.status_code}: {r.text[:120]!r}); the game's API may have changed.")
                return None
            if r.status_code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            try:
                data = r.json()
                item = data[-1] if isinstance(data, list) else data
                assert isinstance(item, dict) and "similarity" in item
            except Exception:
                raise GameChanged(f"Unexpected reply from /api/distance: {r.text[:200]!r}") from None
            self.unknown_streak = 0
            if item.get("egg") or item.get("similarity") is None:
                return None  # easter egg or word not in the game's model
            return float(item["similarity"]), int(item.get("distance") or 0)
        raise RuntimeError("Too many failed requests, giving up.")

    def page_hints(self) -> Optional[dict]:
        """Today's puzzle number and the similarity of the #1 / #10 / #1000 closest words."""
        try:
            html = self._get(BASE_URL + "/").text
            nums = re.findall(r"<b>\s*(-?\d+(?:\.\d+)?)\s*</b>", html)
            out = {"raw_bold_numbers": nums}
            if (pm := re.search(r'id="puzzleNumber">\s*(\d+)', html)):
                out["puzzle"] = int(pm[1])
            if (ym := re.search(r'href="/yesterday-top-1000"[^>]*>\s*<b>\s*([^<\s]+)\s*</b>', html)):
                out["yesterday"] = ym[1]  # the game names yesterday's secret word
            m = re.search(r"(-?\d+\.\d+)\s*</b>,.*?(-?\d+\.\d+).*?(-?\d+\.\d+)\s*\.", html, re.S)
            if m:
                out.update(closest1=float(m[1]), closest10=float(m[2]), closest1000=float(m[3]))
            return out
        except Exception:
            return None


# --------------------------------------------------------------------------- #
# Embedding model
# --------------------------------------------------------------------------- #
def _iter_vectors(path: str, limit: int):
    """Read word2vec/fastText files (.vec text, .vec.gz, or word2vec .bin) with numpy only."""
    import gzip

    opener = gzip.open if path.endswith(".gz") else open
    if path.endswith(".bin"):
        with opener(path, "rb") as f:
            n, dim = map(int, f.readline().split())
            for _ in range(min(n, limit)):
                buf = bytearray()
                while (ch := f.read(1)) not in (b" ", b""):
                    if ch != b"\n":
                        buf += ch
                vec = np.frombuffer(f.read(4 * dim), dtype=np.float32)
                yield buf.decode("utf-8", "ignore"), vec
        return
    with opener(path, "rt", encoding="utf-8", errors="ignore") as f:
        header = f.readline().split()
        dim = int(header[1]) if len(header) == 2 else len(header) - 1
        if len(header) != 2:  # file has no "count dim" header line
            yield header[0], np.asarray(header[1:], dtype=np.float32)
        for i, line in enumerate(f):
            if i >= limit:
                break
            parts = line.rstrip().rsplit(" ", dim)
            if len(parts) != dim + 1:
                continue
            try:
                yield parts[0], np.asarray(parts[1:], dtype=np.float32)
            except ValueError:
                continue


# The public twin of the game's own model: Iddo Yadlin's hebrew-w2v (word2vec,
# skip-gram, 100 dims, Hebrew Wikipedia with prefixes split off; Apache-2.0).
# The site says its model "was trained as described" there. Checked against 18
# real site scores it is off by ~2.5 points (r = 0.99). Copy pinned to a commit
# of github.com/eyalkaufman/semantle-kakianaki, verified by SHA-256.
_SITE_BASE = ("https://raw.githubusercontent.com/eyalkaufman/semantle-kakianaki/"
              "67855af548eea367abc1866f5cad4f61c61709d5/backend/data/")
SITE_MODEL = {
    "hebrew_w2v_words.txt": (_SITE_BASE + "words_full.txt",
                             "ce387872ec6a6cebffee13c3abe317cdc79f6bfb5e0c6ad2e643cb9c1a9af643"),
    "hebrew_w2v_vectors.npy": (_SITE_BASE + "vectors_full.npy",
                               "eb315e22d710cba44c84960abea4f53347d117aa73c08af639c2687c15db0d23"),
}
FASTTEXT_URL = "https://dl.fbaipublicfiles.com/fasttext/vectors-wiki/wiki.he.vec"


def download_file(url: str, path: str, session, sha256: Optional[str] = None) -> None:
    """Download url to path with a progress display, resuming a partial download."""
    import hashlib

    part = path + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    headers = {"Range": f"bytes={have}-"} if have else {}
    print(f"Downloading {os.path.basename(path)} (one time only)")
    done = have
    with session.get(url, headers=headers, stream=True, timeout=60) as r:
        if r.status_code != 416:  # 416 = the partial file is already complete
            r.raise_for_status()
            if have and r.status_code != 206:  # server ignored the resume request
                have = done = 0
            total = have + int(r.headers.get("Content-Length", 0))
            last = 0.0
            with open(part, "ab" if have else "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
                    done += len(chunk)
                    if time.time() - last > 0.5:
                        last = time.time()
                        pct = f"{100 * done / total:5.1f}%" if total else ""
                        print(f"\r  {done / 2**20:7.1f} MB {pct}", end="", flush=True)
    print(f"\r  {done / 2**20:7.1f} MB  done")
    if sha256:
        h = hashlib.sha256()
        with open(part, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        if h.hexdigest() != sha256:
            os.remove(part)
            sys.exit(f"Download of {path} was corrupted (checksum mismatch). Run again to retry.")
    os.replace(part, path)


def load_site_model(folder: str, session) -> tuple[list[str], np.ndarray]:
    for name, (url, sha) in SITE_MODEL.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            download_file(url, path, session, sha)
    raw = open(os.path.join(folder, "hebrew_w2v_words.txt"), encoding="utf-8").read().split("\n")
    vecs = np.load(os.path.join(folder, "hebrew_w2v_vectors.npy"))
    keep = [i for i, w in enumerate(raw[:len(vecs)]) if HEB_WORD.match(w)]
    words = [raw[i] for i in keep]
    vecs = vecs[keep].astype(np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
    return words, vecs


FP_POOL = 30000  # words that get a fingerprint (secrets are almost always among them)
GAME_POOL = 10001  # the game picks its secret from its model's first 10,001 words


def game_pool_size(folder: str) -> int:
    """How many of our (Hebrew-only) words fall inside the game's secret pool: the pool is the first
    GAME_POOL entries of the model's own list, which also holds a few non-Hebrew tokens we drop."""
    raw = open(os.path.join(folder, "hebrew_w2v_words.txt"), encoding="utf-8").read().split("\n")
    return sum(1 for w in raw[:GAME_POOL] if HEB_WORD.match(w))


def fingerprints(vecs: np.ndarray, cache: str, n_pool: int = FP_POOL) -> np.ndarray:
    """
    For each of the n_pool most common words: the scores of its 1st, 11th and
    999th closest words. These are the three numbers the site shows on its home
    page for today's secret ("closest", "10th closest", "1000th closest"; the
    site's code takes the 11th and 999th, so we do too). Computed once (about a
    minute) and saved.
    """
    n_pool = min(n_pool, len(vecs))
    if os.path.exists(cache):
        F = np.load(cache)
        if F.shape == (n_pool, 3):
            return F
    print("One-time setup: measuring each common word's closest words (about a minute)")
    out = np.empty((n_pool, 3), np.float32)
    VT = np.ascontiguousarray(vecs.T)
    for a in range(0, n_pool, 256):
        b = min(a + 256, n_pool)
        S = vecs[a:b] @ VT
        S[np.arange(b - a), np.arange(a, b)] = -9.0  # a word is not its own neighbour
        part = np.partition(S, [-999, -11, -1], axis=1)
        out[a:b] = 100.0 * part[:, [-1, -11, -999]]
        print(f"\r  {100 * b / n_pool:5.1f}%", end="", flush=True)
    print("\r  done   ")
    np.save(cache, out)
    return out


def load_vectors(path: str, limit: int) -> tuple[list[str], np.ndarray]:
    cache = f"{path}.{limit}.heb.npz"
    if os.path.exists(cache):
        z = np.load(cache, allow_pickle=False)
        return [str(w) for w in z["words"]], z["vecs"]

    print(f"Loading {path} (first {limit:,} words) ... this takes a minute the first time")
    words, rows, seen = [], [], set()
    for w, v in _iter_vectors(path, limit):  # files are ordered by frequency
        if HEB_WORD.match(w) and w not in seen:
            seen.add(w)
            words.append(w)
            rows.append(v)
    if not words:
        sys.exit(f"No Hebrew words found in {path} - is it a Hebrew word2vec/fastText file?")
    vecs = np.asarray(rows, dtype=np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
    np.savez(cache, words=np.array(words), vecs=vecs)
    print(f"Kept {len(words):,} Hebrew words (cached to {cache})")
    return words, vecs


# --------------------------------------------------------------------------- #
# Solver
# --------------------------------------------------------------------------- #
PREFIXES = sorted(["ו", "ה", "ב", "ל", "מ", "ש", "כ", "וה", "וב", "ול", "ומ", "וש", "וכ",
                   "שה", "שב", "של", "שמ", "מה", "לה", "בה", "כש", "כשה", "ושה", "מש"],
                  key=len, reverse=True)
FINALS, NON_FINAL_END = set("ךםןףץ"), set("כמנפצ")


def base_word_bonus(w: str, idx: dict, i: int) -> float:
    """0 for a normal word; negative for forms that are unlikely to be the secret."""
    if _FINAL_MID.search(w):
        return -10.0                      # final letter mid-word: junk token
    pen = 0.0
    if len(w) == 2:
        pen -= 0.15
    if w[-1] in NON_FINAL_END and len(w) > 2:
        pen -= 0.1                        # e.g. ending in מ instead of ם: mostly typos/abbreviations
    for k in _PREFIX_LENS:                # longest prefix first, as before
        if len(w) - k >= 2 and w[:k] in _PREFIX_SET and idx.get(w[k:], 10**9) < i:
            pen -= 0.25                   # prefix + a more common word: an inflected form
            break
    return pen


_FINAL_MID = re.compile("[ךםןףץ].")
_PREFIX_SET = frozenset(PREFIXES)
_PREFIX_LENS = sorted({len(p) for p in PREFIXES}, reverse=True)


class Solver:
    """
    Two ways of reading the scores, chosen automatically:

    1. Score matching (default). With a model close to the game's, the score of a
       guess g should be about 100*cos(secret, g). Every word gets a likelihood
       from how well 100*cos(word, g_i) matches the returned scores (and, before
       any guess, from how well its own closest-word scores match the three on
       the site's home page), using a
       Student-t noise model (a few far-off scores can't knock out the right
       word). The noise level is measured from the game as it goes. Until one
       word is clearly most likely, the next guess is the most informative probe:
       the word whose score would best tell the likely secrets apart.
    2. Pattern matching (fallback). If the scores turn out to be far from the
       local model (another model, or the site retrained), it ranks words by the
       correlation of their similarities with the scores, re-ranked by how well
       they reproduce which guesses scored higher than which.
    Parameters were tuned on simulated games (see the comments).
    """
    # score matching
    sigma = 3.0        # minimum score noise, in points (measured: ~2.5)
    sig_mult = 1.2     # noise estimate = this x the 3 best-fitting words' error
    nu = 4.0           # Student-t tail weight
    switch_sigma = 6.0 # above this noise, switch to pattern matching
    confident = 0.35   # guess the top word outright once it is this likely
    K = 300            # likely secrets considered when choosing a probe
    n_probe = 4000     # common words that may serve as probes
    prior_scale = 4.0  # weight of the "ordinary word" prior
    # The game draws the secret from the first 10,001 words of its model (randint(0, 10000) in the
    # server code) and never repeats one: words outside that pool, or past answers, start far behind.
    # A penalty rather than a ban, so clear evidence can still win (simulated: 6.68 -> 6.17 guesses).
    pool_size, pool_bonus, pool_outside = 10001, 0.0, -12.0
    n_seeds = 0        # fixed opening guesses (0: openers are chosen like any probe)
    K_open = 3000      # likely secrets considered for the first few guesses
    fp_shape_sigma = 1.2   # home-page hints: how closely their pattern must match (points)
    fp_offset_sigma = 4.0  # ... and how much a shared offset is tolerated
    rare_pen = 1.5     # words without a fingerprint (rare words) start slightly behind
    force_pattern = False  # True for models known to be far from the game's (fastText)
    # pattern matching
    temp = 16.0        # how strongly good guesses outweigh bad ones
    close_w = 0.15     # pull toward the best guess so far
    freq_w = 0.02      # preference for common words
    pair_w, tau, m_top, shortlist = 1.0, 0.03, 12, 3000  # pairwise re-ranking
    stall_after, explore_k = 5, 15  # exploring when stuck

    def __init__(self, words: list[str], vecs: np.ndarray, oracle: Oracle,
                 history: Optional[dict] = None, verbose: bool = True,
                 pool_size: Optional[int] = None, past_answers: Iterable[str] = ()):
        self.words, self.vecs, self.oracle = words, vecs, oracle
        self.idx = {w: i for i, w in enumerate(words)}
        # word -> [similarity, rank]   (similarity None = unknown to the game)
        self.history: dict[str, list] = history or {}
        self.verbose = verbose
        # Prior: the secret is an ordinary base word, so prefer frequent words and
        # push down prefixed forms (והבית, לבית) and junk tokens.
        n = len(words)
        self.prior = -self.freq_w * np.log1p(np.arange(n) / 1000.0)
        self.prior += np.array([base_word_bonus(w, self.idx, i) for i, w in enumerate(words)],
                               dtype=np.float32)
        if pool_size is not None:
            self.pool_size = pool_size
        self.pool = np.full(n, self.pool_outside, np.float32)
        self.pool[:self.pool_size] = self.pool_bonus
        for w in past_answers:                    # the game never reuses a secret
            if w in self.idx:
                self.pool[self.idx[w]] = self.pool_outside
        self.cur_sigma = self.sigma
        self.fp_ll: Optional[np.ndarray] = None
        self.mode = "score"
        self._stall, self._last_best = 0, -100.0
        self._seeds: list[str] = []

    # ---- bookkeeping ------------------------------------------------------ #
    def _ask(self, word: str) -> Optional[tuple[float, int]]:
        if word in self.history:
            sim, rank = self.history[word]
            return None if sim is None else (sim, rank)
        res = self.oracle(word)
        self.history[word] = [None, 0] if res is None else [res[0], res[1]]
        if self.verbose:
            n = len(self.history)
            if res is None:
                print(c(f"{n:4d}  {word:<16}   (unknown to the game)", "2"))
            else:
                best = self.best()
                tag = f"rank {res[1]}/1000" if res[1] > 0 else ""
                line = f"{n:4d}  {word:<16} {res[0]:7.2f}  {tag:<15}"
                if best[0] == word:
                    line = c(line + "  << new best", "1;32" if res[1] > 0 else "1")
                elif res[1] > 0:
                    line = c(line, "32") + f"  best: {best[0]} ({best[1]:.2f})"
                else:
                    line += f"  best: {best[0]} ({best[1]:.2f})"
                print(line)
        return res

    def scored(self) -> list[tuple[str, float, int]]:
        return [(w, s, r) for w, (s, r) in self.history.items() if s is not None]

    def best(self) -> tuple[str, float, int]:
        sc = self.scored()
        return max(sc, key=lambda t: t[1]) if sc else ("-", -100.0, 0)

    def solved(self) -> Optional[str]:
        for w, s, r in self.scored():
            if s >= 99.99 or r == 1000:
                return w
        return None

    def _obs(self):
        obs = [(w, s, r) for w, s, r in self.scored() if w in self.idx]
        G = self.vecs[[self.idx[w] for w, _, _ in obs]] if obs else None
        y = np.array([s for _, s, _ in obs], dtype=np.float32)
        ranks = np.array([r for _, _, r in obs], dtype=np.float32)
        return obs, G, y, ranks

    def _mask_guessed(self, score: np.ndarray) -> np.ndarray:
        for wd in self.history:  # never repeat a guess (or a word the game doesn't know)
            if wd in self.idx:
                score[self.idx[wd]] = -np.inf
        return score

    # ---- mode 1: score matching ------------------------------------------- #
    def _t(self, x: np.ndarray, sig: float) -> np.ndarray:
        return -(self.nu + 1) / 2 * np.log1p(x * x / (self.nu * sig * sig))

    def set_hints(self, F: np.ndarray, hints: tuple[float, float, float]) -> None:
        """Use the site's closest / 10th / 1000th closest scores as evidence before guessing.
        The pattern of the three must match closely; a shared offset (the site's model
        differing slightly from ours) is tolerated."""
        if any(h is None for h in hints) or not np.all(np.isfinite(np.asarray(hints, np.float64))):
            return            # incomplete hints: guess without them rather than poison every score
        r = np.asarray(hints, np.float32)[None, :] - F
        m = r.mean(1, keepdims=True)
        ll = self._t(r - m, self.fp_shape_sigma).sum(1) + self._t(m[:, 0], self.fp_offset_sigma)
        top = float(ll.max())
        avg = float(np.log(np.mean(np.exp(ll - top))) + top)  # a word we can't check: average fit
        self.fp_ll = np.full(len(self.words), avg - self.rare_pen, np.float32)
        self.fp_ll[:len(F)] = ll

    def loglik(self) -> Optional[np.ndarray]:
        obs, G, y, _ = self._obs()
        if len(obs) < 2 and self.n_seeds > 0 and self.fp_ll is None:
            return None
        ll = np.zeros(len(self.words), np.float32)
        if obs:
            R = y[None, :] - 100.0 * (self.vecs @ G.T)              # N x k residuals
            if len(obs) >= 6:  # measure the real noise from the best-fitting words
                msr = (R * R).mean(1)
                typical = np.sqrt(np.partition(msr, 3)[:3].mean())
                self.cur_sigma = float(np.clip(typical * self.sig_mult, self.sigma, 25.0))
            ll = self._t(R, self.cur_sigma).sum(1)
        sc = ll + self.prior_scale * self.prior + self.pool
        if self.fp_ll is not None:
            sc = sc + self.fp_ll
        return self._mask_guessed(sc)

    def probe(self, sc: np.ndarray) -> str:
        k = self.K_open if len(self.scored()) < 3 else self.K  # wide view while little is known
        K = np.argpartition(-sc, k)[:k]
        K = K[np.argsort(-sc[K])]
        p = np.exp(sc[K] - sc[K[0]])
        p /= p.sum()
        if p[0] >= self.confident:
            return self.words[K[0]]
        # Expected information from guessing q: how much q's predicted score
        # varies across the likely secrets, relative to the noise; plus q's own
        # chance of being the secret.
        Q = np.unique(np.concatenate([K, np.arange(min(self.n_probe, len(self.words)))]))
        Q = Q[np.isfinite(sc[Q])]
        P = 100.0 * (self.vecs[Q] @ self.vecs[K].T)
        mu = P @ p
        var = np.maximum((P * P) @ p - mu * mu, 0)
        pk = dict(zip(K.tolist(), p.tolist()))
        own = np.array([pk.get(q, 0.0) for q in Q.tolist()])
        val = 0.5 * np.log1p(var / self.cur_sigma ** 2) + 3.0 * own
        return self.words[Q[int(np.argmax(val))]]

    # ---- mode 2: pattern matching ----------------------------------------- #
    def candidates(self, top: int = 20) -> list[tuple[str, float]]:
        obs, G, y, ranks = self._obs()
        if len(obs) < 3:
            return []
        # good guesses (and words in the top 1000) carry the most information
        w = np.exp((y - y.max()) / self.temp) + 0.05
        w *= 1.0 + 2.0 * (ranks > 0) + 3.0 * (ranks / 1000.0)
        w /= w.sum()
        C = self.vecs @ G.T
        yc = y - (w * y).sum()
        Cm = C - (C @ w)[:, None]
        corr = (Cm @ (w * yc)) / np.sqrt(((Cm * Cm) @ w) * (w * yc * yc).sum() + 1e-12)
        score = self._mask_guessed(corr + self.close_w * C[:, int(np.argmax(y))] + self.prior)
        n = min(self.shortlist, len(score) - 1)
        ids = np.argpartition(-score, n)[:n]
        ids = ids[np.isfinite(score[ids])]
        # re-rank by how well each word reproduces which guesses beat which
        Cs = C[ids]
        topi = np.argsort(-y)[:self.m_top]
        I, J, W = [], [], []
        for i in topi:
            for j in range(len(y)):
                if y[i] - y[j] > 1.0:
                    I.append(i)
                    J.append(j)
                    W.append(w[i] * min(1.0, (y[i] - y[j]) / 10))
        base = score[ids]
        z = (base - base.mean()) / (base.std() + 1e-9)
        if I:
            W = np.array(W, np.float32)
            W /= W.sum()
            ll = -np.logaddexp(0, -(Cs[:, I] - Cs[:, J]) / self.tau) @ W
            z = z + self.pair_w * (ll - ll.mean()) / (ll.std() + 1e-9)
        o = np.argsort(-z)[:top]
        return [(self.words[ids[k]], float(z[k])) for k in o]

    def pattern_pick(self) -> Optional[str]:
        # with a far-off model, pattern matching needs a broad base: play all openers
        for w in (self._seeds if self.force_pattern else []):
            if w not in self.history:
                return w
        cands = self.candidates(top=40)
        if not cands:
            return None
        pick = cands[0][0]
        if self._stall > self.stall_after and self._stall % 2 == 1:
            # stuck: alternate with the strong candidate least like recent guesses
            recent = [w for w in list(self.history)[-8:] if w in self.idx]
            if recent:
                R = self.vecs[[self.idx[w] for w in recent]]
                top = [w for w, _ in cands[:self.explore_k]]
                T = self.vecs[[self.idx[w] for w in top]]
                pick = top[int(np.argmin((T @ R.T).max(axis=1)))]
        return pick

    # ---- main loop -------------------------------------------------------- #
    def next_guess(self) -> Optional[str]:
        sc = self.loglik()
        limit = self.switch_sigma * (0.75 if self.mode == "pattern" else 1.0)  # no flip-flopping
        mode = "pattern" if self.force_pattern or (sc is not None and self.cur_sigma > limit
                                                   and len(self.scored()) >= 8) else "score"
        if mode != self.mode and self.verbose and not self.force_pattern:
            print(c(f"      (scores are ~{self.cur_sigma:.0f} points off this model: "
                    + ("switching to pattern matching)" if mode == "pattern" else "back to score matching)"),
                    "33"))
        self.mode = mode
        if self.mode == "pattern":
            return self.pattern_pick()
        return self.probe(sc) if sc is not None else None

    def run(self, max_guesses: int = 400, seeds: list[str] = SEEDS) -> Optional[str]:
        self._seeds = list(seeds)
        for s in seeds[:self.n_seeds]:
            if (hit := self.solved()):
                return hit
            if s not in self.history:
                self._ask(s)
        self._last_best = self.best()[1]
        while len(self.history) < max_guesses:
            if (hit := self.solved()):
                return hit
            g = self.next_guess()
            if g is None:  # too few known words yet: try the next common word
                g = next((w for w in self.words[::50] if w not in self.history), None)
                if g is None:
                    break
            self._ask(g)
            cur = self.best()[1]
            self._stall = 0 if cur > self._last_best + 0.01 else self._stall + 1
            self._last_best = max(self._last_best, cur)
        return self.solved()


# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser(description="Hebrew Semantle solver")
    ap.add_argument("--vectors", default=None,
                    help="use another model: a word2vec/fastText .vec, .vec.gz or .bin file "
                         "(default: the public twin of the game's model, downloaded automatically, ~72 MB)")
    ap.add_argument("--fasttext", action="store_true",
                    help="use fastText wiki.he.vec (~1 GB, downloaded if missing) instead")
    ap.add_argument("--limit", type=int, default=200_000, help="vocabulary size for --vectors files")
    ap.add_argument("--max-guesses", type=int, default=400)
    ap.add_argument("--delay", type=float, default=0.0,
                    help="fixed seconds between requests (default 0: send in bursts, exactly as fast "
                         "as the server's rate limit allows; 3 also never trips it)")
    ap.add_argument("--seed", action="append", help="extra starting word(s), can repeat")
    ap.add_argument("--record", metavar="JSON",
                    help="website mode: add the day's result (with hint words) to this JSON file; "
                         "skips a day that is already done, exits with code 1 if not solved")
    ap.add_argument("--status", metavar="JSON", help="write what this run did to this file (for the website)")
    args = ap.parse_args()

    global COLOR
    COLOR = _setup_console()
    api = SemantleAPI(delay=args.delay)
    status = {"checked_at": _utc_now(), "outcome": "error", "message": "The run stopped unexpectedly."}

    def finish(outcome: str, message: str, code: int = 0) -> None:
        status.update(outcome=outcome, message=message)
        if args.status:
            _write_json(args.status, status)
        print(message)
        if code:
            sys.exit(code)

    # Which day's puzzle is the site showing right now? Puzzle #1 was 2022-02-21, so the
    # puzzle number gives the game's own date, whatever the clock or time zone says.
    hints = api.page_hints()
    if not hints or not hints.get("puzzle"):
        if args.record:
            finish("error", "Couldn't read the game's home page (the site may be down).", 1)
        hints = hints or {}
        day = dt.datetime.now(dt.timezone.utc).date().isoformat()  # the site's code uses UTC days
    else:
        day = (FIRST_PUZZLE_DATE + dt.timedelta(days=hints["puzzle"] - 1)).isoformat()
    status.update(puzzle=hints.get("puzzle"), date=day)
    print(f"The site is showing puzzle #{hints.get('puzzle', '?')} ({day})")

    entry = None
    if args.record:
        records = read_records(args.record)
        if confirm_yesterday(records, day, hints):
            _write_json(args.record, sort_records(records))
        entry = next((e for e in records if e.get("date") == day and e.get("word")), None)
        if entry:
            finish("already_solved", f"Puzzle #{hints['puzzle']} is already solved; waiting for the next word.")
            return

    if args.fasttext and not args.vectors:
        args.vectors = "wiki.he.vec"
        if not os.path.exists(args.vectors) and not os.path.exists(f"{args.vectors}.{args.limit}.heb.npz"):
            download_file(FASTTEXT_URL, args.vectors, api.s)
    if args.vectors:
        if not os.path.exists(args.vectors) and not os.path.exists(f"{args.vectors}.{args.limit}.heb.npz"):
            sys.exit(f"Model file not found: {args.vectors}")
        words, vecs = load_vectors(args.vectors, args.limit)
    else:
        words, vecs = load_site_model(os.path.dirname(os.path.abspath(__file__)), api.s)
    print(f"Model: {len(words):,} words")
    idx = {w: i for i, w in enumerate(words)}

    if "closest1" in hints:
        print(f"Puzzle #{hints['puzzle']}: the closest word scores {hints['closest1']}, "
              f"10th closest {hints['closest10']}, 1000th closest {hints['closest1000']}")
    elif not args.vectors and not args.fasttext:
        # worth about 3 guesses a night: say so loudly (a GitHub warning when run in Actions)
        print("::warning::Could not read the closest-word scores from the game's home page; "
              "guessing without them. The page may have changed.")

    # Guesses are saved per day, so you can stop (Ctrl+C) and resume for free.
    hist_file = f"semantle_guesses_{day}.json"
    history = json.load(open(hist_file, encoding="utf-8")) if os.path.exists(hist_file) else {}
    if history:
        print(f"Resuming with {len(history)} saved guesses from {hist_file}")

    folder = os.path.dirname(os.path.abspath(__file__))
    pool_n = None if (args.vectors or args.fasttext) else game_pool_size(folder)
    past = [e["word"] for e in (read_records(args.record) if args.record else []) if e.get("word") and e.get("date") != day]
    solver = Solver(words, vecs, api.guess, history, pool_size=pool_n, past_answers=past)
    solver.force_pattern = args.fasttext
    seeds = (args.seed or []) + SEEDS
    # fastText is far from the site's model: start with the 24 fixed, varied openers.
    # Otherwise openers are picked per game as the most informative words.
    solver.n_seeds = len(args.seed or []) + (len(SEEDS) if args.fasttext else 0)
    if not args.vectors and not args.fasttext and "closest1000" in hints:
        folder = os.path.dirname(os.path.abspath(__file__))
        F = fingerprints(vecs, os.path.join(folder, f"hebrew_w2v_fp{FP_POOL}.npy"))
        solver.set_hints(F, (hints["closest1"], hints["closest10"], hints["closest1000"]))
    pace = f"one guess every {args.delay:g} seconds" if args.delay > 0 else "in bursts, as fast as the site allows"
    print(f"Guessing ({pace}; Ctrl+C to stop, run again to resume)\n")
    started = time.time()
    stopped_by = None
    try:
        answer = solver.run(max_guesses=args.max_guesses, seeds=seeds)
    except KeyboardInterrupt:
        answer = None
        print("\nStopped.")
    except RuntimeError as e:  # GameChanged, or the game refusing requests
        answer, stopped_by = None, e
        print(f"\nStopped: {e}", file=sys.stderr)
    finally:
        with open(hist_file, "w", encoding="utf-8") as f:
            json.dump(solver.history, f, ensure_ascii=False, indent=1)

    print()
    mins = (time.time() - started) / 60
    if answer:
        print(c(f"*** The secret word is: {answer} ***", "1;32"))
        print(f"Found in {len(solver.history)} guesses ({mins:.1f} min this run).")
    else:
        top = sorted(solver.scored(), key=lambda t: -t[1])[:15]
        print(f"Not solved yet after {len(solver.history)} guesses. Closest so far:")
        for w, s, r in top:
            print(f"   {w:<16} {s:7.2f}  {('rank ' + str(r)) if r > 0 else ''}")
        print("Run again to continue, or add hints with --seed WORD.")

    if stopped_by is not None:
        # nothing is recorded for the day: the next run starts again (the guesses are kept)
        if args.record:
            finish("error", f"Stopped: {stopped_by}", 1)
        sys.exit(1)

    if args.record:
        path = [[w, v[0], v[1]] for w, v in solver.history.items() if v[0] is not None]
        new = {
            "date": day,
            "puzzle": hints.get("puzzle"),
            "word": answer,
            "guesses": len(solver.history) if answer else None,
            "solved_at": _utc_now(),
            "hints": {k: hints.get(k) for k in ("closest1", "closest10", "closest1000")},
            # the path to the answer: [word, score, rank] in guessing order (unknown words left out)
            "path": path,
        }
        if answer:
            # (written hints are added by hints.py from Wikipedia/Wiktionary: no extra game requests)
            new["model_error"] = model_error(vecs, idx, answer, {w: (sc, rk) for w, sc, rk in path})
        write_record(args.record, new)
        print(f"Saved to {args.record}")
        if answer:
            finish("solved", f"Puzzle #{hints.get('puzzle')} cracked in {len(solver.history)} guesses.")
        else:
            finish("not_solved", f"Puzzle #{hints.get('puzzle')} not cracked yet after "
                                 f"{len(solver.history)} guesses; a later run will keep trying.", 1)


# --------------------------------------------------------------------------- #
# Website extras
# --------------------------------------------------------------------------- #
def model_error(vecs, idx, answer: str, known: dict) -> Optional[float]:
    """Typical gap (points) between the game's scores and our model's, for the stats page.
    If this jumps one day, the game has probably changed its model."""
    a = idx.get(answer)
    pts = [(s, idx[w]) for w, (s, r) in known.items() if w in idx and w != answer and s is not None]
    if a is None or len(pts) < 3:
        return None
    diff = np.array([s - 100.0 * float(vecs[i] @ vecs[a]) for s, i in pts])
    return round(float(np.sqrt(np.mean(diff ** 2))), 2)


def confirm_yesterday(records: list, day: str, hints: dict) -> bool:
    """The game's home page names yesterday's word: mark our answer as confirmed (or add the
    day if we missed it). Returns True if anything changed."""
    site_word = hints.get("yesterday")
    if not site_word:
        return False
    yday = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    e = next((e for e in records if e.get("date") == yday), None)
    if e is None:
        records.append({"date": yday, "puzzle": (hints.get("puzzle") or 1) - 1, "word": site_word,
                        "guesses": None, "confirmed": True, "missed": True})
        return True
    if e.get("confirmed") is not None and e.get("site_word", site_word) == site_word:
        return False
    e["confirmed"] = e.get("word") == site_word
    if not e["confirmed"]:
        e["site_word"] = site_word
    return True


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def sort_records(records: list) -> list:
    return sorted(records, key=lambda e: e.get("date", ""), reverse=True)


def read_records(path: str) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def write_record(path: str, entry: dict) -> None:
    """Insert or replace the entry for entry['date'] (keeping its 'confirmed' mark); newest first."""
    records = read_records(path)
    old = next((e for e in records if e.get("date") == entry["date"]), {})
    for k in ("confirmed", "site_word"):
        if k in old and k not in entry:
            entry[k] = old[k]
    records = [e for e in records if e.get("date") != entry["date"]] + [entry]
    _write_json(path, sort_records(records))


if __name__ == "__main__":
    main()
