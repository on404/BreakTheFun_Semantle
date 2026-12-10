#!/usr/bin/env python3
"""
Written hints for each day's word, from Hebrew Wiktionary and Hebrew Wikipedia: part of speech,
a short description, a dictionary definition and the opening sentence of the Wikipedia article,
from vaguest to most specific. The answer itself, and forms of it with prefixes or endings,
is masked as ___ so no hint gives the word away.

These use only Wikimedia's public APIs, never the game: so they can be added for past days too.
Texts are CC BY-SA; the site credits the source of every hint.

    python hints.py --fill site/data/answers.json     # add hints to days that have none
    python hints.py אחריות                            # preview the hints for a word
"""
import json
import re
import sys
import urllib.parse

import requests

UA = {"User-Agent": "BreakTheFun-Semantle/1.0 (+https://github.com/on404/BreakTheFun_Semantle)"}
WIKT = "https://he.wiktionary.org/w/api.php"
WIKI_SUMMARY = "https://he.wikipedia.org/api/rest_v1/page/summary/"
NIQQUD = re.compile("[\u0591-\u05BD\u05BF-\u05C7]")   # vowel points and accents, but not the maqaf (־)
PREFIXES = sorted(["ו", "ה", "ב", "ל", "מ", "ש", "כ", "וה", "וב", "ול", "ומ", "וש", "שה", "שב", "של", "מה", "לה", "בה", "כש"],
                  key=len, reverse=True)
MAX_LEN = 220


def plain(text: str) -> str:
    """Wikitext -> plain text, without niqqud."""
    t = NIQQUD.sub("", text)
    t = re.sub(r"<ref[^>]*?/>|<ref.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"<[^>]+>", "", t)
    for _ in range(3):                                   # nested templates
        t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+ ([^\]]+)\]", r"\1", t)
    t = t.replace("'''", "").replace("''", "")
    t = re.sub(r"\s+", " ", t).strip(" ,;:-–")
    return t


# endings for plural, construct and possessive forms (בתים, בתי, ספרו, ממשלות, ילדיהם ...)
SUFFIXES = sorted(["ים", "ות", "י", "ה", "ת", "ו", "יו", "יה", "יהם", "יהן", "הם", "הן", "נו", "ינו", "כם", "יכם", "תו", "תה", "תם",
                   "ית", "יות", "ותיו", "ותיה", "ותם"], key=len, reverse=True)


FINALS = str.maketrans("ךםןףץ", "כמנפצ")


def _nf(w: str) -> str:
    """Final letters as ordinary ones, so יהלום matches inside יהלומים."""
    return w.translate(FINALS)


def _skeleton(w: str) -> str:
    """Letters without the vowel letters ו and י: בית/בתים -> בת, עיר/ערים -> ער."""
    return w.replace("ו", "").replace("י", "")


def mask(text: str, word: str) -> str:
    """Replace the answer and its close forms (prefixed, inflected, plural) with ___.
    Words are compared with final letters made ordinary (יהלום inside יהלומים)."""
    stem = word[:-1] if len(word) > 3 and word[-1] in "הת" else word   # e.g. ממשלה / ממשלת
    W, ST, skel = _nf(word), _nf(stem), _nf(_skeleton(stem))

    def forms(tok: str):
        yield tok
        for p in PREFIXES:
            if tok.startswith(p) and len(tok) - len(p) >= 2:
                yield tok[len(p):]

    def hide(m: re.Match) -> str:
        tok = m.group(0)
        if W in _nf(tok):
            return "___"
        for core in forms(tok):
            c = _nf(core)
            if c == W or (len(stem) >= 3 and c.startswith(ST)):
                return "___"
            if len(skel) >= 2:                   # same letters once vowel letters and endings are gone
                for cut in [""] + [x for x in SUFFIXES if core.endswith(x) and len(core) - len(x) >= 2]:
                    if len(skel) <= 2 and not cut:
                        continue              # עיר / עור: two letters alone say too little
                    base = core[: len(core) - len(cut)] if cut else core
                    if _nf(_skeleton(base)) == skel or (len(base) > 2 and base[-1] in "הת" and _nf(_skeleton(base[:-1])) == skel):
                        return "___"
        return tok

    return re.sub(r"[א-ת]+", hide, text)


def short(text: str) -> str:
    if len(text) <= MAX_LEN:
        return text
    cut = text[:MAX_LEN]
    return (cut[: cut.rfind(" ")] if " " in cut else cut) + "…"


def _wikt_page(title: str, s: requests.Session) -> str:
    r = s.get(WIKT, params={"action": "parse", "page": title, "prop": "wikitext", "redirects": 1,
                            "format": "json", "formatversion": 2}, timeout=20)
    data = r.json()
    return "" if "error" in data else data.get("parse", {}).get("wikitext", "")


def wiktionary(word: str, s: requests.Session) -> dict:
    """Part of speech (and gender) and definitions of the first entry on the Hebrew Wiktionary page."""
    wt = _wikt_page(word, s)
    if not wt:   # entries are often titled with niqqud: find one whose plain spelling is the word
        r = s.get(WIKT, params={"action": "query", "list": "search", "srsearch": word, "srlimit": 10,
                                "format": "json", "formatversion": 2}, timeout=20)
        for hit in r.json().get("query", {}).get("search", []):
            if NIQQUD.sub("", hit["title"]).replace("\u05BE", "") == word:
                wt = _wikt_page(hit["title"], s)
                break
    if not wt:
        return {}
    # a page can hold several words with the same spelling: use the first entry only
    parts = re.split(r"\n==[^=].*?==\s*\n", "\n" + wt)
    wt = next((p for p in parts if re.search(r"^#(?![:*#])", p, re.M)), wt)
    out = {}
    pos = re.search(r"\|\s*חלק דיבר\s*=\s*([^|\n}]+)", wt)
    gender = re.search(r"\|\s*מין\s*=\s*([^|\n}]+)", wt)
    if pos:
        p = plain(pos.group(1))
        g = plain(gender.group(1)) if gender else ""
        out["pos"] = p + (f", {g}" if g and g not in p else "")
    defs = []
    for line in wt.splitlines():
        if re.match(r"#(?![:*#])", line):                 # a definition, not an example or sub-item
            d = plain(line.lstrip("#"))
            if len(d) >= 4:
                defs.append(d)
    out["defs"] = defs[:3]
    return out


WIKI_API = "https://he.wikipedia.org/w/api.php"


def _wiki_summary(title: str, s: requests.Session) -> dict:
    r = s.get(WIKI_SUMMARY + urllib.parse.quote(title), timeout=20)
    if r.status_code != 200:
        return {}
    d = r.json()
    return {} if d.get("type") == "disambiguation" else d


def wikipedia(word: str, s: requests.Session) -> dict:
    d = _wiki_summary(word, s)
    if not d:
        # No plain article: look for one titled "<word> (topic)" or "<word> <something>".
        r = s.get(WIKI_API, params={"action": "query", "list": "search", "srsearch": f'intitle:"{word}"',
                                    "srlimit": 10, "format": "json", "formatversion": 2}, timeout=20)
        titles = [h["title"] for h in r.json().get("query", {}).get("search", [])] if r.ok else []
        good = [t for t in titles if re.fullmatch(re.escape(word) + r" \([^)]+\)", t)]
        good += [t for t in titles if t.startswith(word + " ") and t not in good and len(t.split()) <= 3]
        for t in good[:2]:
            d = _wiki_summary(t, s)
            if d:
                break
    if not d:
        return {}
    extract = NIQQUD.sub("", d.get("extract") or "")
    first = re.split(r"(?<=[.!?])\s", extract, maxsplit=1)[0] if extract else ""
    return {"description": NIQQUD.sub("", d.get("description") or ""), "first": first,
            "url": (d.get("content_urls") or {}).get("desktop", {}).get("page")}


def clues_for(word: str, s: requests.Session = None) -> list:
    """[{kind, he, src}] from vague to specific; [] if nothing usable was found."""
    s = s or requests.Session()
    s.headers.update(UA)
    wt, wp = {}, {}
    try:
        wt = wiktionary(word, s)
    except Exception as e:
        print(f"  Wiktionary: {e}", file=sys.stderr)
    try:
        wp = wikipedia(word, s)
    except Exception as e:
        print(f"  Wikipedia: {e}", file=sys.stderr)
    wikt_src = f"https://he.wiktionary.org/wiki/{urllib.parse.quote(word)}"
    out, seen = [], set()
    def add(kind, text, src):
        text = short(mask(text, word)).strip()
        if len(text) < 3 or text in seen or text.replace("___", "").strip(" ,.;:-") == "":
            return
        seen.add(text)
        out.append({"kind": kind, "he": text, "src": src})
    if wt.get("pos"):
        add("pos", wt["pos"], wikt_src)
    if wp.get("description"):
        add("description", wp["description"], wp.get("url"))
    for d in wt.get("defs", [])[:2]:
        add("definition", d, wikt_src)
    if wp.get("first"):
        add("wiki", wp["first"], wp.get("url"))
    return out


def fill(path: str, limit: int = 40) -> None:
    with open(path, encoding="utf-8") as f:
        records = json.load(f)
    s = requests.Session()
    s.headers.update(UA)
    done = remasked = 0
    for e in records:
        if e.get("word") and "clues" not in e and done < limit:
            e["clues"] = clues_for(e["word"], s)
            done += 1
            print(f"{e['date']} #{e.get('puzzle')}: {len(e['clues'])} hints")
        # saved hints get the current masking rules too (they improve over time)
        for c in e.get("clues") or []:
            m = mask(c.get("he", ""), e["word"]) if e.get("word") else c.get("he", "")
            if m != c.get("he"):
                c["he"] = m; remasked += 1
    if remasked:
        print(f"Re-masked {remasked} saved hint(s).")
    if done or remasked:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=1)
        import os
        os.replace(path + ".tmp", path)
    print(f"Added hints for {done} day(s).")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--fill":
        fill(sys.argv[2])
    elif len(sys.argv) >= 2:
        for w in sys.argv[1:]:
            print(w, json.dumps(clues_for(w), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
