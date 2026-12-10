"""Talking to Hebrew Semantle: its address, the polite request pacing, and the guess API.
Part of semantle_solver.py, split out so each piece can be read and tested on its own."""
from __future__ import annotations

import datetime as dt
import os
import re
import sys
import time
from typing import Optional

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
