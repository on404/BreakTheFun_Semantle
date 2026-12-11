"""days.json: the archive the home page, calculator, stats page and extension load."""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import build_site  # noqa: E402


def test_only_the_newest_days_keep_hints():
    records = json.load(open(os.path.join(ROOT, "site", "data", "answers.json"), encoding="utf-8"))
    light = build_site.light_archive(records)
    assert len(light) == len(records)
    newest = sorted(r["date"] for r in records)[-build_site.HINT_DAYS:]
    for full, lite in zip(records, light):
        if full["date"] in newest:
            assert lite == full                                  # today and the day before: untouched
        else:
            assert "clues" not in lite
            assert {k: v for k, v in full.items() if k != "clues"} == lite   # everything else kept
    s = lambda x: len(json.dumps(x, ensure_ascii=False, separators=(",", ":")))
    assert s(light) < s(records)
