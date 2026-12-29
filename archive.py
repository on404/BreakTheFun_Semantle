"""The website's archive (site/data/answers.json): reading, writing and checking each day's record.
Part of semantle_solver.py, split out so each piece can be read and tested on its own."""
from __future__ import annotations

import datetime as dt
import json
import os
from typing import Optional

import numpy as np

# --------------------------------------------------------------------------- #
# Website extras
# --------------------------------------------------------------------------- #
def model_error(vecs, idx, answer: str, known: dict) -> Optional[float]:
    """Typical gap (points) between the game's scores and our model's, for the stats page.
    A day solved in few guesses gives a rougher number. If this jumps one day, the game has probably changed its model."""
    a = idx.get(answer)
    pts = [(s, idx[w]) for w, (s, r) in known.items() if w in idx and w != answer and s is not None]
    if a is None or not pts:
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
