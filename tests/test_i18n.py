"""Hebrew and English texts stay in step, and every text the pages ask for exists."""
import os
import re

import pytest

from conftest import ROOT

SITE = os.path.join(ROOT, "site")


def texts(lang):
    src = open(os.path.join(SITE, "i18n.js"), encoding="utf-8").read()
    he, en = src.index("he: {"), src.index("en: {")
    block = src[he:en] if lang == "he" else src[en:]
    import ast
    return {k: ast.literal_eval(v) for k, v in re.findall(r"""\b([A-Z][A-Za-z_0-9]*): ("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""", block)}


HE, EN = texts("he"), texts("en")


def test_counts_look_right():
    assert len(HE) > 250 and "H45" in HE and "<a href=" in HE["H45"]


def test_same_keys_in_both_languages():
    assert sorted(set(HE) - set(EN)) == [] and sorted(set(EN) - set(HE)) == []


@pytest.mark.parametrize("key", sorted(HE))
def test_same_placeholders_and_tags(key):
    ph = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
    tags = lambda s: sorted(re.findall(r"</?(\w+)", s))
    assert ph(HE[key]) == ph(EN[key]), f"{key}: {{…}} differ"
    assert tags(HE[key]) == tags(EN[key]), f"{key}: HTML tags differ"


def used_keys():
    keys = set()
    for name in ("index.html", "calc.html", "calc.js", "stats.html", "privacy.html", "opening-words.html", "llm.html", "llm.js", "common.js", "explain.js"):
        s = open(os.path.join(SITE, name), encoding="utf-8").read()
        keys |= set(re.findall(r'data-i18n(?:-html|-aria|-title|-ph)?="(\w+)"', s))
        keys |= set(re.findall(r'\bt\("([A-Z][A-Za-z_0-9]*)"', s))
        keys |= set(re.findall(r'tn\("([A-Z][A-Za-z_0-9]*)"', s))
    ext = os.path.join(ROOT, "extension")
    for name in ("popup.html", "popup.js"):
        s = open(os.path.join(ext, name), encoding="utf-8").read()
        keys |= set(re.findall(r'data-i18n(?:-aria|-title|-ph)?="(\w+)"', s)) | set(re.findall(r'\bt\("([A-Z][A-Za-z_0-9]*)"', s))
    return keys


def test_every_text_the_pages_use_exists():
    missing = sorted(k for k in used_keys() if k not in HE and not k.endswith("_"))   # "CL_" + kind is built
    assert missing == []


def test_no_text_key_is_defined_twice():
    s = open(os.path.join(ROOT, "site", "i18n.js"), encoding="utf-8").read()
    cut = s.index("en: {")
    for part in (s[:cut], s[cut:]):
        keys = re.findall(r"(?:^ {4}|, )([A-Z][A-Za-z_0-9]*): [\"']", part, re.M)
        assert not {k for k in keys if keys.count(k) > 1}
