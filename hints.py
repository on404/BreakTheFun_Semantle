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
import os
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


def _root(w: str) -> str:
    """Consonants that carry the root: without vowel letters (ו י א ה), a plural/dual ים ending, and
    with ordinary final letters. עימות -> עמת, התעמת -> תעמת, אופניים -> פנ, נחקר -> נחקר.
    (ות stays: in עימות or חנות it is part of the word.)"""
    w = _nf(w)
    if len(w) > 4 and w.endswith(_nf("ים")):
        w = w[:-2]
    return "".join(c for c in w if c not in "ויאה")


def _subseq(need: str, have: str) -> bool:
    it = iter(have)
    return all(c in it for c in need)


def _skeleton(w: str) -> str:
    """Letters without the vowel letters ו and י: בית/בתים -> בת, עיר/ערים -> ער."""
    return w.replace("ו", "").replace("י", "")


def _rules_hide(tok: str, word: str) -> bool:
    """The spelling rules alone: is this token the answer, or a prefixed/inflected/plural form of it?"""
    return mask(tok, word, sim=None) != tok


def mask(text: str, word: str, sim=None) -> str:
    """Replace the answer and its close forms (prefixed, inflected, plural) with ___.
    With sim (token -> similarity to the answer, from the word model, or None if unknown), the model
    has the last word: rule hits it scores as unrelated are shown again (ספרד for ספר), and words that
    share the answer's root letters and score as related are hidden too (התעמת for עימות).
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

    if sim is None:
        return re.sub(r"[א-ת]+", hide, text)
    need = _root(word)

    def judged(m: re.Match) -> str:
        tok = m.group(0)
        if _nf(tok) == W:
            return "___"
        s = sim(tok)
        by_rules = hide(m) != tok
        if by_rules:
            whole = len(word) >= 4 and W in _nf(tok)        # יהלומן still shows יהלום: keep hidden
            # a word with the answer's whole root (חוקר for חקירה) needs to be clearly unrelated to show
            same_root = len(need) >= 2 and _subseq(need, _root(tok))
            return tok if (s is not None and s < (0.30 if same_root else 0.40) and not whole) else "___"
        if s is not None and s >= 0.45 and len(need) >= 2 and _subseq(need, _root(tok)) and len(_root(tok)) <= len(need) + 2:
            return "___"
        # the other way round: words the answer is built from (ריקוד, שרוקד for רקדן; מלוכה for ממלכה),
        # with or without a prefix (the model knows words without their prefixes)
        for core in forms(tok):
            r, s = _root(core), sim(core)
            if s is not None and s >= 0.45 and len(r) >= 3 and r in need and len(need) - len(r) <= 1:
                return "___"
        return tok

    return re.sub(r"[א-ת]+", judged, text)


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


def related(text: str, word: str, sim) -> float:
    """How close a hint's words are to the answer in the word model: the average of its 3 closest words
    (0 without the model). Tells the meanings of one spelling apart. The answer itself doesn't count."""
    best = []
    for tok in set(re.findall(r"[א-ת]{3,}", mask(text, word, sim))) if sim else []:
        known = [x for x in (sim(tok), *(sim(tok[len(p):]) for p in PREFIXES if tok.startswith(p) and len(tok) - len(p) >= 3))
                 if x is not None]
        if known:
            best.append(max(known))
    best = sorted(best, reverse=True)[:3]
    return sum(best) / len(best) if best else 0.0


def _definitions(entry: str) -> list:
    defs = []
    for line in entry.splitlines():
        if re.match(r"#(?![:*#])", line):                 # a definition, not an example or sub-item
            d = plain(line.lstrip("#"))
            if len(d) >= 4:
                defs.append(d)
    return defs[:3]


def _entries(wt: str) -> list:
    """The words on one Wiktionary page (same spelling, different words) that have definitions."""
    return [p for p in re.split(r"\n==[^=].*?==\s*\n", "\n" + wt) if _definitions(p)]


def _derived(wt: str) -> set:
    """The words a Wiktionary page lists as derived from its own (the נגזרות section)."""
    m = re.search(r"\n===+\s*נגזרות\s*===+\s*\n(.*?)(?=\n==|\Z)", "\n" + wt, re.S)
    return set(re.findall(r"[א-ת]+", plain(m.group(1)))) if m else set()


def base_form(word: str, s: requests.Session) -> dict:
    """For a word with no dictionary entry of its own: the definitions of the verb it comes from.
    An infinitive (לנוע) is explained under the past form (נע); a verbal noun or participle (נטישה)
    under a word of the same root that lists it among its derived words (נטש)."""
    if word.startswith("ל") and len(word) >= 4:
        rest = word[1:]
        for title in dict.fromkeys([rest, rest.replace("ו", ""), _skeleton(rest)]):
            for entry in _entries(_wikt_page(title, s)) if len(title) >= 2 else []:
                if re.search(r"\|\s*בניין\s*=", entry):       # a verb's entry
                    return {"pos": "פועל", "defs": _definitions(entry), "title": title}
    r = s.get(WIKT, params={"action": "query", "list": "backlinks|search", "bltitle": word, "blnamespace": 0, "bllimit": 200,
                            "srsearch": word, "srlimit": 30, "format": "json", "formatversion": 2}, timeout=20)
    found = r.json().get("query", {})             # pages that link to the word, then pages that mention it
    titles = list(dict.fromkeys(NIQQUD.sub("", h["title"]) for h in found.get("backlinks", []) + found.get("search", [])))
    need = _root(word)
    titles = [t for t in titles if t != word and re.fullmatch(r"[א-ת]+", t) and len(_root(t)) >= 2 and _subseq(_root(t), need)]
    for title in titles[:6]:
        wt = _wikt_page(title, s)
        if word in _derived(wt) and _entries(wt):
            return {"defs": _definitions(_entries(wt)[0]), "title": title}
    return {}


def wiktionary(word: str, s: requests.Session, sim=None) -> dict:
    """Part of speech (and gender) and definitions from the word's Hebrew Wiktionary page: its first
    entry, unless the word model says another word with the same spelling is clearly the one meant."""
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
    # a page can hold several words with the same spelling
    parts = _entries(wt)
    if parts:
        fit = [related(" ".join(_definitions(p)), word, sim) for p in parts]
        best = fit.index(max(fit))
        wt = parts[best] if fit[best] >= fit[0] + 0.10 else parts[0]
    out = {}
    pos = re.search(r"\|\s*חלק דיבר\s*=\s*([^|\n}]+)", wt)
    gender = re.search(r"\|\s*מין\s*=\s*([^|\n}]+)", wt)
    if pos:
        p = plain(pos.group(1))
        g = plain(gender.group(1)) if gender else ""
        out["pos"] = p + (f", {g}" if g and g not in p else "")
    out["defs"] = _definitions(wt)
    return out


WIKI_API = "https://he.wikipedia.org/w/api.php"


def _wiki_summary(title: str, s: requests.Session) -> dict:
    r = s.get(WIKI_SUMMARY + urllib.parse.quote(title), timeout=20)
    if r.status_code != 200:
        return {}
    d = r.json()
    return {} if d.get("type") == "disambiguation" else d


def wikipedia(word: str, s: requests.Session) -> dict:
    d, narrow = _wiki_summary(word, s), False
    if not d:
        # No plain article: look for one titled "<word> (topic)" or "<word> <something>".
        r = s.get(WIKI_API, params={"action": "query", "list": "search", "srsearch": f'intitle:"{word}"',
                                    "srlimit": 10, "format": "json", "formatversion": 2}, timeout=20)
        titles = [h["title"] for h in r.json().get("query", {}).get("search", [])] if r.ok else []
        good = [t for t in titles if re.fullmatch(re.escape(word) + r" \([^)]+\)", t)]
        good += [t for t in titles if t.startswith(word + " ") and t not in good and len(t.split()) <= 3]
        for t in good[:2]:
            d, narrow = _wiki_summary(t, s), "(" in t
            if d:
                break
    if not d:
        return {}
    extract = NIQQUD.sub("", d.get("extract") or "")
    first = re.split(r"(?<=[.!?])\s", extract, maxsplit=1)[0] if extract else ""
    return {"description": NIQQUD.sub("", d.get("description") or ""), "first": first, "narrow": narrow,
            "url": (d.get("content_urls") or {}).get("desktop", {}).get("page")}


class FetchFailed(RuntimeError):
    """Neither Wiktionary nor Wikipedia answered: try again another night, don't save 'no hints'."""


MAX_CLUE_TRIES = 4   # nights a day with no hints is looked up again (sources get new articles)


def clues_for(word: str, s: requests.Session = None, sim=None) -> list:
    """[{kind, he, src}] from vague to specific; [] if nothing usable was found."""
    s = s or requests.Session()
    s.headers.update(UA)
    wt, wp, failed = {}, {}, 0
    try:
        wt = wiktionary(word, s, sim)
    except Exception as e:
        failed += 1
        print(f"  Wiktionary: {e}", file=sys.stderr)
    try:
        wp = wikipedia(word, s)
    except Exception as e:
        failed += 1
        print(f"  Wikipedia: {e}", file=sys.stderr)
    if failed == 2:
        raise FetchFailed(f"both sources failed for {word}")
    # No dictionary entry, and no article or only one on a special meaning (נסיגה (אדריכלות) is a step in
    # a wall, not a retreat): try the word's base form, and keep whichever is closer to the answer.
    if not failed and not wt.get("defs") and (not wp or wp["narrow"]):
        try:
            base = base_form(word, s)
        except Exception as e:
            base = {}
            print(f"  Wiktionary (base form): {e}", file=sys.stderr)
        if base and (not wp or related(" ".join(base["defs"]), word, sim) >= related(wp["description"] + " " + wp["first"], word, sim)):
            wt, wp = {**base, **{k: v for k, v in wt.items() if v}}, {}
    wikt_src = f"https://he.wiktionary.org/wiki/{urllib.parse.quote(wt.get('title', word))}"
    out, seen = [], set()
    def add(kind, text, src):
        text = short(mask(text, word, sim)).strip()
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


def model_judge(folder: str):
    """word -> (token -> similarity) from the solver's word model, if its files are already here
    (the nightly run has them cached); None otherwise, and the spelling rules work alone."""
    if not os.path.exists(os.path.join(folder, "hebrew_w2v_vectors.npy")):
        return None
    try:
        import semantle_solver as S
        words, vecs = S.load_site_model(folder, requests.Session())
    except Exception as e:  # never let hints fail because of the model
        print(f"  (word model not used: {e})", file=sys.stderr)
        return None
    idx = {w: i for i, w in enumerate(words)}

    def for_word(word):
        if word not in idx:
            return None
        v = vecs[idx[word]]
        return lambda t: float(vecs[idx[t]] @ v) if t in idx else None
    return for_word


def fill(path: str, limit: int = 40) -> None:
    with open(path, encoding="utf-8") as f:
        records = json.load(f)
    s = requests.Session()
    s.headers.update(UA)
    judge = model_judge(os.environ.get("BTF_MODEL_DIR", os.path.dirname(os.path.abspath(__file__))))
    done = remasked = 0
    for e in records:
        retry = e.get("clues") == [] and e.get("clue_tries", 1) < MAX_CLUE_TRIES
        if e.get("word") and ("clues" not in e or retry) and done < limit:
            try:
                found = clues_for(e["word"], s, judge(e["word"]) if judge else None)
            except FetchFailed as err:
                print(f"{e['date']} #{e.get('puzzle')}: {err}; will try again next run")
                continue
            done += 1
            e["clues"] = found
            if found:
                e.pop("clue_tries", None)
            else:                                   # nothing usable yet: count the night, look again later
                e["clue_tries"] = e.get("clue_tries", 0) + 1
            print(f"{e['date']} #{e.get('puzzle')}: {len(e['clues'])} hints")
        # saved hints get the current masking rules too (they improve over time)
        for c in e.get("clues") or []:
            m = mask(c.get("he", ""), e["word"], judge(e["word"]) if judge else None) if e.get("word") else c.get("he", "")
            if m != c.get("he"):
                c["he"] = m; remasked += 1
    if remasked:
        print(f"Re-masked {remasked} saved hint(s).")
    if done or remasked:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)
    print(f"Added hints for {done} day(s).")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--fill":
        fill(sys.argv[2])
    elif len(sys.argv) >= 2:
        judge = model_judge(os.environ.get("BTF_MODEL_DIR", os.path.dirname(os.path.abspath(__file__))))
        for w in sys.argv[1:]:
            print(w, json.dumps(clues_for(w, sim=judge(w) if judge else None), ensure_ascii=False, indent=1))
    else:
        print(__doc__)
