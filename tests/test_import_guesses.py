"""import_guesses.py: a solver guess log becomes an archive day, and existing days are never changed."""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import import_guesses as I  # noqa: E402

LOG = {"בית": [22.89, -1], "מים": [42.07, -1], "מנהרה": [100.0, 1000], "אחרי": [10.0, -1]}


def test_entry_from_log():
    e = I.entry_from_log("2026-11-27", LOG)
    assert (e["puzzle"], e["word"], e["guesses"], e["confirmed"]) == (1741, "מנהרה", 3, True)
    assert e["path"] == [["בית", 22.89, -1], ["מים", 42.07, -1], ["מנהרה", 100.0, 1000]]   # stops at the answer


def test_unsolved_log_is_refused():
    try:
        I.entry_from_log("2026-11-27", {"בית": [22.89, -1]})
    except ValueError:
        return
    raise AssertionError("an unsolved log was accepted")


def test_existing_day_is_kept(tmp_path, monkeypatch):
    rec = tmp_path / "answers.json"
    rec.write_text(json.dumps([{"date": "2026-11-27", "puzzle": 1741, "word": "מנהרה", "guesses": 2,
                                "path": [["מנהרה", 100.0, 1000]], "confirmed": True}], ensure_ascii=False), encoding="utf-8")
    log = tmp_path / "semantle_guesses_2026-11-27.json"
    log.write_text(json.dumps(LOG, ensure_ascii=False), encoding="utf-8")
    before = rec.read_text(encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["import_guesses.py", str(log), "--record", str(rec)])
    I.main()
    assert rec.read_text(encoding="utf-8") == before
