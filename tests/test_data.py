"""answers.json keeps its shape (the nightly run checks it before saving, too)."""
import copy

import check_data


def test_the_archive_is_valid(answers):
    assert check_data.check(answers) == []


def broken(answers, change):
    a = copy.deepcopy(answers)
    change(a)
    return check_data.check(a)


def test_problems_are_caught(answers):
    assert broken(answers, lambda a: a[0].update(puzzle=a[0]["puzzle"] + 1))
    assert broken(answers, lambda a: a.append(copy.deepcopy(a[0])))
    assert broken(answers, lambda a: a[0].update(word="hello"))
    assert broken(answers, lambda a: a[0]["path"].append(["x", 500, 1]))
    assert broken(answers, lambda a: a[0].update(clues=[{"kind": "wiki", "he": a[0]["word"]}]))
    assert broken(answers, lambda a: a[0].update(clues=[{"kind": "wiki", "he": "x", "src": "javascript:alert(1)"}]))
    assert check_data.check({"not": "a list"})
