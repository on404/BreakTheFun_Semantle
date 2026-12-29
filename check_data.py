#!/usr/bin/env python3
"""
Checks site/data/answers.json before it is saved or published, so a solver bug or a change
in the game can never put broken data on the site. Exits with code 1 and a list of problems.

    python check_data.py site/data/answers.json
"""
import datetime as dt
import json
import re
import sys

FIRST_PUZZLE_DATE = dt.date(2022, 2, 21)   # puzzle #1
HEB = re.compile(r"^[א-ת]{2,24}$")


def is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def check(records) -> list[str]:
    errs = []
    if not isinstance(records, list):
        return ["the file must hold a list of days"]
    seen = set()
    for k, e in enumerate(records):
        where = f"entry {k + 1}"
        if not isinstance(e, dict):
            errs.append(f"{where}: not an object")
            continue
        date = e.get("date")
        try:
            day = dt.date.fromisoformat(date)
            where = date
        except (TypeError, ValueError):
            errs.append(f"{where}: bad date {date!r}")
            continue
        if date in seen:
            errs.append(f"{date}: appears twice")
        seen.add(date)
        if e.get("puzzle") != (day - FIRST_PUZZLE_DATE).days + 1:
            errs.append(f"{date}: puzzle {e.get('puzzle')!r} doesn't match the date")
        word = e.get("word")
        if word is not None and not (isinstance(word, str) and HEB.match(word)):
            errs.append(f"{date}: word {word!r} isn't a Hebrew word")
        g = e.get("guesses")
        if g is not None and not (isinstance(g, int) and 1 <= g <= 1000):
            errs.append(f"{date}: guesses {g!r} out of range")
        for key in ("path", "ladder"):
            for item in e.get(key) or []:
                if not (isinstance(item, list) and len(item) == 3 and isinstance(item[0], str)
                        and is_num(item[1]) and -100 <= item[1] <= 100 and isinstance(item[2], int)):
                    errs.append(f"{date}: bad {key} item {item!r}")
                    break
        if word and e.get("path") and not any(w == word and s >= 99.99 for w, s, _ in e["path"]):
            errs.append(f"{date}: the guess path doesn't end with the answer scoring 100")
        clues = e.get("clues")
        if clues is not None:
            if not isinstance(clues, list) or not all(isinstance(c, dict) and isinstance(c.get("he"), str) for c in clues):
                errs.append(f"{date}: bad clues")
            elif any(c.get("src") and not re.match(r"https://he\.(wiktionary|wikipedia)\.org/", str(c["src"])) for c in clues):
                errs.append(f"{date}: a hint links somewhere other than Hebrew Wiktionary/Wikipedia")
            elif word and any(word in c["he"] for c in clues):
                errs.append(f"{date}: a written hint gives the answer away")
        tries = e.get("clue_tries")
        if tries is not None and not (isinstance(tries, int) and 0 <= tries <= 20):
            errs.append(f"{date}: clue_tries {tries!r} out of range")
        me = e.get("model_error")
        if me is not None and not (is_num(me) and 0 <= me < 50):
            errs.append(f"{date}: model_error {me!r} out of range")
        if "confirmed" in e and not isinstance(e["confirmed"], bool):
            errs.append(f"{date}: confirmed must be true/false")
    dates = [e.get("date") for e in records if isinstance(e, dict)]
    if dates != sorted(dates, reverse=True):
        errs.append("days are not in newest-first order")
    return errs


def warnings(records: list) -> list[str]:
    """Not errors, but worth a look: the newest day's gap between the game's scores and our model
    jumping well above the recent norm usually means the game switched to a different model."""
    days = [e for e in records if isinstance(e, dict) and isinstance(e.get("model_error"), (int, float))]
    if days and (days[0].get("guesses") or 99) <= 3:        # one or two scores: only a huge gap means anything
        return [f"model gap {days[0]['model_error']:.2f} on the newest day: the game may have changed its model"] if days[0]["model_error"] > 10 else []
    gaps = [e["model_error"] for e in days if (e.get("guesses") or 99) > 3]
    if len(gaps) < 4:
        return []
    newest, recent = gaps[0], sorted(gaps[1:8])
    median = recent[len(recent) // 2]
    if newest > median + 1.5 or newest > 5:
        return [f"model gap {newest:.2f} on the newest day (recent median {median:.2f}): the game may have changed its model"]
    return []


def main(path: str) -> None:
    try:
        with open(path, encoding="utf-8") as f:
            records = json.load(f)
    except (OSError, ValueError) as e:
        sys.exit(f"{path}: can't read it as JSON ({e})")
    errs = check(records)
    if errs:
        print(f"{path}: {len(errs)} problem(s):")
        for x in errs:
            print("  -", x)
        sys.exit(1)
    for w in warnings(records):
        print(f"::warning::{w}")          # shows on the GitHub run; the check itself still passes
    print(f"{path}: OK ({len(records)} days)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "site/data/answers.json")
