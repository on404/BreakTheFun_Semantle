#!/usr/bin/env python3
"""
Weekly check that the game still works the way the solver expects.

Reads the game's home page and its script, and records a fingerprint: the API addresses the
script calls, the version header it sends, and the page markers the solver reads (puzzle
number, the three closest-word scores, yesterday's word). If the fingerprint differs from
monitor/game_fingerprint.json, it prints what changed and exits with code 1, so GitHub emails
the repo owner before a night's run breaks. The first run just records the fingerprint.

    python watch_game.py              # compare (record if there is nothing to compare with)
    python watch_game.py --accept     # record the current fingerprint as the new normal

A slow or briefly broken site is not a change: each page is retried with growing pauses, an error
page never counts as the game's page, and a difference is only reported if it is still there when
the game is checked again a minute later. If the game can't be reached at all, that is said plainly
(exit code 2) instead.
"""
import json
import os
import re
import sys
import time

import requests

BASE = os.environ.get("SEMANTLE_URL", "https://semantle.ishefi.com").rstrip("/")
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitor", "game_fingerprint.json")
UA = {"User-Agent": "BreakTheFun-Semantle/1.0 (+https://github.com/on404/BreakTheFun_Semantle)"}
TRIES = 4                                              # per page: pauses of 5, 10, 20 seconds between
PAUSE = float(os.environ.get("WATCH_PAUSE", "5"))      # first pause, doubled each time
RECHECK = float(os.environ.get("WATCH_RECHECK", "60"))  # wait before confirming a difference


class Unreachable(RuntimeError):
    """The game's site could not be read (network error or an error page), so nothing is known."""


def get(s, url: str) -> str:
    """A page's text, retried on network errors and on busy/broken replies (429 and 5xx)."""
    last = None
    for k in range(TRIES):
        try:
            r = s.get(url, timeout=30)
            if r.status_code == 200:
                return r.text
            last = f"HTTP {r.status_code}"
            if r.status_code != 429 and r.status_code < 500:
                break                                  # 404 and the like: retrying won't help
        except requests.RequestException as e:
            last = type(e).__name__
        if k < TRIES - 1:
            time.sleep(PAUSE * 2 ** k)
    raise Unreachable(f"{url}: {last}")


def fingerprint(html: str, scripts: dict) -> dict:
    js = "\n".join(scripts.values())
    return {
        "scripts": sorted(scripts),
        "api_paths": sorted(set(re.findall(r"/api/[A-Za-z_/-]+", js))),
        "version_header": sorted(set(re.findall(r"X-SH-Version['\"]?\s*:\s*['\"]([^'\"]+)", js))),
        "page_has_puzzle_number": bool(re.search(r'id="puzzleNumber"', html)),
        "page_has_closest_scores": bool(re.search(r"(-?\d+\.\d+)\s*</b>,.*?(-?\d+\.\d+).*?(-?\d+\.\d+)\s*\.", html, re.S)),
        "page_has_yesterday_word": "/yesterday-top-1000" in html,
    }


def fetch() -> dict:
    s = requests.Session()
    s.headers.update(UA)
    html = get(s, BASE + "/")
    scripts = {}
    for src in re.findall(r'<script[^>]+src="(/static/[^"?]+)', html):   # the game's own scripts
        scripts[src] = get(s, BASE + src)
    return fingerprint(html, scripts)


def differences(before: dict, now: dict) -> dict:
    return {k: (before.get(k), now.get(k)) for k in set(before) | set(now) if before.get(k) != now.get(k)}


def main() -> None:
    try:
        now = fetch()
    except Unreachable as e:
        print(f"Could not read the game's site, so nothing was compared ({e}). "
              "If this repeats, the game may be down or blocking requests.")
        sys.exit(2)
    if "--accept" in sys.argv or not os.path.exists(FILE):
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(now, f, indent=1)
        print("Recorded the game's fingerprint:", json.dumps(now, ensure_ascii=False))
        return
    with open(FILE, encoding="utf-8") as f:
        before = json.load(f)
    changed = differences(before, now)
    if changed:                       # look again before raising the alarm: a half-updated page passes
        time.sleep(RECHECK)
        try:
            now = fetch()
        except Unreachable as e:
            print(f"The game looked different, then could not be read again ({e}); will check next time.")
            sys.exit(2)
        changed = differences(before, now)
    if not changed:
        print("The game looks the same as before:", json.dumps(now, ensure_ascii=False))
        return
    print("The game has changed; check that the solver still works:")
    for k, (a, b) in sorted(changed.items()):
        print(f"  {k}: {a!r} -> {b!r}")
    print("If everything still works, record the new state with: python watch_game.py --accept")
    sys.exit(1)


if __name__ == "__main__":
    main()
