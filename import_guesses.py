"""Add solved days to the website's archive from the solver's own guess logs.

When you run the solver on your computer, it saves every guess with the game's score and rank in
semantle_guesses_YYYY-MM-DD.json. If the nightly run missed that day, this puts it in the archive:

    python import_guesses.py semantle_guesses_2026-11-27.json [more files...]

Only solved logs count (a guess the game scored 100). A day already in the archive is never changed.
The written hints for an imported day are added by the next nightly run (hints.py).
"""
import argparse
import datetime as dt
import os
import re
import sys

import semantle_solver as S
from check_data import check

HERE = os.path.dirname(os.path.abspath(__file__))
ANSWERS = os.path.join(HERE, "site", "data", "answers.json")


def entry_from_log(day: str, history: dict) -> dict:
    """The archive entry for one day's guess log: {word: [score, rank]} in guessing order."""
    won = [w for w, v in history.items() if v and v[0] is not None and (v[1] == 1000 or v[0] >= 99.99)]
    if not won:
        raise ValueError("not solved in this log (no guess scored 100)")
    answer = won[0]
    path = []
    for w, v in history.items():
        if v and v[0] is not None:
            path.append([w, float(v[0]), int(v[1])])
        if w == answer:
            break
    return {
        "date": day,
        "puzzle": (dt.date.fromisoformat(day) - S.FIRST_PUZZLE_DATE).days + 1,
        "word": answer,
        "guesses": len(path),
        "solved_at": None,                                   # the log does not say when
        "hints": {"closest1": None, "closest10": None, "closest1000": None},
        "path": path,
        "model_error": None,
        "confirmed": True,                                   # the game itself scored it 100
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("logs", nargs="+", help="semantle_guesses_YYYY-MM-DD.json files")
    ap.add_argument("--record", default=ANSWERS, help="the archive to add to (default: the website's)")
    args = ap.parse_args()

    import json
    records = S.read_records(args.record)
    have = {e.get("date"): e for e in records}
    new = {}
    for f in args.logs:
        m = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(f))
        if not m:
            print(f"{f}: skipped, no date in the file name"); continue
        day = m.group(1)
        try:
            e = entry_from_log(day, json.load(open(f, encoding="utf-8")))
        except (ValueError, OSError) as err:
            print(f"{f}: skipped, {err}"); continue
        old = have.get(day) or new.get(day)
        if old:
            same = old.get("word") == e["word"]
            print(f"{day} #{e['puzzle']} {e['word']}: already in the archive"
                  + ("" if same else f" as {old.get('word')!r}, left unchanged"))
            continue
        new[day] = e
    if not new:
        print("Nothing to add."); return

    # the gap between the game's scores and our model's, as the stats page shows for every day
    try:
        import requests
        words, vecs = S.load_site_model(HERE, requests.Session())
        idx = {w: i for i, w in enumerate(words)}
        for e in new.values():
            e["model_error"] = S.model_error(vecs, idx, e["word"], {w: (s, r) for w, s, r in e["path"]})
    except Exception as err:   # no model here: the day is still worth adding
        print(f"(model gap left empty: {err})")

    merged = S.sort_records([r for r in records if r.get("date") not in new] + list(new.values()))
    errs = check(merged)
    if errs:
        sys.exit("Not saved, the archive would not pass its checks:\n  " + "\n  ".join(errs))
    S._write_json(args.record, merged)
    for e in sorted(new.values(), key=lambda e: e["date"]):
        print(f"Added {e['date']} #{e['puzzle']} {e['word']}: {e['guesses']} guesses, model gap {e['model_error']}")


if __name__ == "__main__":
    main()
