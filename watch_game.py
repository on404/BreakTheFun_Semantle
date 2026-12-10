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
"""
import json
import os
import re
import sys

import requests

BASE = os.environ.get("SEMANTLE_URL", "https://semantle.ishefi.com").rstrip("/")
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitor", "game_fingerprint.json")
UA = {"User-Agent": "BreakTheFun-Semantle/1.0 (+https://github.com/on404/BreakTheFun_Semantle)"}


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
    html = s.get(BASE + "/", timeout=30).text
    scripts = {}
    for src in re.findall(r'<script[^>]+src="(/static/[^"?]+)', html):   # the game's own scripts
        scripts[src] = s.get(BASE + src, timeout=30).text
    return fingerprint(html, scripts)


def main() -> None:
    now = fetch()
    if "--accept" in sys.argv or not os.path.exists(FILE):
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(now, f, indent=1)
        print("Recorded the game's fingerprint:", json.dumps(now, ensure_ascii=False))
        return
    with open(FILE, encoding="utf-8") as f:
        before = json.load(f)
    changed = {k: (before.get(k), now.get(k)) for k in set(before) | set(now) if before.get(k) != now.get(k)}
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
