#!/usr/bin/env python3
"""
Builds the website for GitHub Pages: copies site/ to _site/, fills in the latest puzzle
number/date in the HTML (spoiler-free: never the word), and writes data/status.json (what
the last run did), feed.xml (RSS) and sitemap.xml.

    python build_site.py site _site [--status status.json] [--outcome success|failure]
"""
import argparse
import datetime as dt
from zoneinfo import ZoneInfo
import json
import re
import os
import shutil
import struct
from email.utils import format_datetime
from xml.sax.saxutils import escape

SITE_URL = "https://on404.github.io/BreakTheFun_Semantle/"
CALC_WORDS = 50000  # words in the calculator's in-browser model (the most common ones)


# Words from earlier example buttons that aren't among the most common words: kept so the calculator
# still knows them, and so the model file (cached by every visitor) doesn't change for nothing.
KEEP_CALC_WORDS = {"לאפה", "נביחה"}


def build_calc_model(out_dir: str, answers: list, n_words: int = CALC_WORDS, top_cache: str = "") -> bool:
    """A small copy of the word model for the calculator page: the n most common words,
    vectors compressed to 8 bits each (one scale per word). Files:
      model/words.txt  one word per line, most common first
      model/vecs.bin   header 'BTFV' uint32 n, uint32 dim, then n float32 scales, then n*dim int8
    Uses the same model files as the solver (downloads them if missing)."""
    import numpy as np
    import semantle_solver as S

    folder = os.path.dirname(os.path.abspath(S.__file__))
    try:
        import requests
        words, vecs = S.load_site_model(folder, requests.Session())
    except Exception as e:  # no network or model: the page says the calculator is unavailable
        print(f"Calculator model not built: {e}")
        return False
    keep = [i for i, w in enumerate(words[: n_words * 2]) if S.base_word_bonus(w, {}, i) > -1][:n_words]
    # every day's answer must be in the calculator's word list, even a rare one
    idx = {w: i for i, w in enumerate(words)}
    have = set(keep)
    keep += sorted({idx[e["word"]] for e in answers if e.get("word") in idx} - have)
    # ...and every word used in the calculator page's examples and placeholders
    import re
    page = "".join(open(os.path.join(out_dir, n), encoding="utf-8").read()       # page and its script
                   for n in ("calc.html", "calc.js") if os.path.exists(os.path.join(out_dir, n)))
    example_words = set(re.findall(r"[א-ת]{2,}", " ".join(re.findall(r"EXAMPLES = \[(.*?)\];", page, re.S)
                                                         + re.findall(r'placeholder="([^"]*)"', page))))
    example_words |= KEEP_CALC_WORDS
    keep += sorted({idx[w] for w in example_words if w in idx} - set(keep))
    V = vecs[keep]
    scale = np.abs(V).max(axis=1) / 127.0
    Q = np.round(V / scale[:, None]).astype(np.int8)
    os.makedirs(os.path.join(out_dir, "model"), exist_ok=True)
    with open(os.path.join(out_dir, "model", "words.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(words[i] for i in keep))
    with open(os.path.join(out_dir, "model", "vecs.bin"), "wb") as f:
        f.write(b"BTFV" + struct.pack("<II", len(keep), V.shape[1]))
        f.write(scale.astype("<f4").tobytes())
        f.write(Q.tobytes())
    # each day's word as its compressed vector, for the browser extension: its packed copy of the
    # model was made earlier and doesn't have later days' words, so it fetches this (about 400 bytes)
    os.makedirs(os.path.join(out_dir, "model", "target"), exist_ok=True)
    pos = {w: j for j, w in enumerate(keep)}
    for e in answers:
        if e.get("word") in idx and e.get("puzzle") is not None and idx[e["word"]] in pos:
            j = pos[idx[e["word"]]]
            with open(os.path.join(out_dir, "model", "target", f"{e['puzzle']}.json"), "w") as f:
                json.dump({"s": float(scale[j]), "q": Q[j].tolist()}, f, separators=(",", ":"))
    # each day's 1000 closest words (over the whole vocabulary, as the game ranks them),
    # so the page can rank anything typed against that day's word
    # A day's list never changes, so lists from earlier runs are reused (top_cache) when given.
    os.makedirs(os.path.join(out_dir, "model", "top"), exist_ok=True)
    if top_cache:
        os.makedirs(top_cache, exist_ok=True)
    reused = 0
    for e in answers:
        if e.get("word") not in idx or e.get("puzzle") is None:
            continue
        dest = os.path.join(out_dir, "model", "top", f"{e['puzzle']}.json")
        cached = os.path.join(top_cache, f"{e['puzzle']}-{e['word']}.json") if top_cache else ""
        if cached and os.path.exists(cached):
            shutil.copyfile(cached, dest); reused += 1
            continue
        a = idx[e["word"]]
        sims = vecs @ vecs[a]
        sims[a] = -9.0
        top = np.argpartition(-sims, 1000)[:1000]
        top = top[np.argsort(-sims[top])]
        with open(dest, "w", encoding="utf-8") as f:
            json.dump([[words[i], round(100.0 * float(sims[i]), 2)] for i in top], f, ensure_ascii=False,
                      separators=(",", ":"))
        if cached:
            shutil.copyfile(dest, cached)
    print(f"Calculator model: {len(keep):,} words x {V.shape[1]} dims; top-1000 lists for "
          f"{sum(1 for e in answers if e.get('word') in idx)} days ({reused} reused)")
    return True


HE_DAYS = ["יום ב׳", "יום ג׳", "יום ד׳", "יום ה׳", "יום ו׳", "שבת", "יום א׳"]   # Monday first, as Python counts
HE_MONTHS = ["ינו׳", "פבר׳", "מרץ", "אפר׳", "מאי", "יוני", "יולי", "אוג׳", "ספט׳", "אוק׳", "נוב׳", "דצמ׳"]


def texts(site_dir: str, lang: str = "he") -> dict:
    """The interface texts of one language from i18n.js (each is a JavaScript string literal)."""
    src = open(os.path.join(site_dir, "i18n.js"), encoding="utf-8").read()
    part = src[src.index("he: {"):src.index("en: {")] if lang == "he" else src[src.index("en: {"):]
    import ast   # the texts are JavaScript strings in "double" or 'single' quotes
    return {k: ast.literal_eval(v) for k, v in re.findall(r"""\b([A-Z][A-Za-z_0-9]*): ("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""", part)}


def he_texts(site_dir: str) -> dict:
    return texts(site_dir, "he")


def split_i18n(out_dir: str) -> None:
    """One texts file per language (i18n.he.js, i18n.en.js) instead of both in i18n.js, so a page
    downloads only the language it shows. The Hebrew file also carries the English text of any key
    that has no Hebrew yet, the same fallback the page used before."""
    src = os.path.join(out_dir, "i18n.js")
    if not os.path.exists(src):
        return
    he, en = texts(out_dir, "he"), texts(out_dir, "en")
    for lang, d in (("he", {**en, **he}), ("en", en)):
        with open(os.path.join(out_dir, f"i18n.{lang}.js"), "w", encoding="utf-8") as f:
            f.write(f"window.I18N = {{{lang}: " + json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "};\n")
    os.remove(src)


def he_date(iso: str) -> str:            # like the page's own Hebrew date: "יום ה׳, 10 בדצמ׳ 2026"
    d = dt.date.fromisoformat(iso)
    return f"{HE_DAYS[d.weekday()]}, {d.day} ב{HE_MONTHS[d.month - 1]} {d.year}"


def prerender(out_dir: str, answers: list, status: dict, now: dt.datetime) -> list:
    """Put the Hebrew texts and the day's puzzle details into the pages themselves, so a visitor
    (or a search engine) sees real content before any script runs, and nothing jumps when it does.
    Never the word itself, the hints or the guesses: those stay behind a click."""
    from html import escape as esc
    T = he_texts(out_dir)
    made = []
    tr = lambda k, **p: re.sub(r"\{(\w+)\}", lambda m: str(p.get(m.group(1), m.group(0))), T.get(k, k))
    for name in ("index.html", "calc.html", "stats.html", "llm.html", "privacy.html", "opening-words.html"):
        path = os.path.join(out_dir, name)
        page = open(path, encoding="utf-8").read()
        # text of elements marked data-i18n="KEY" (only plain-text elements)
        page = re.sub(r'(<[^>]*\bdata-i18n="(\w+)"[^>]*>)([^<]*)(<)', lambda m: m.group(1) + esc(T.get(m.group(2), m.group(3)), quote=False) + m.group(4), page)
        page = re.sub(r'(<[^>]*\bdata-i18n-html="(\w+)"[^>]*>)(</)', lambda m: m.group(1) + T.get(m.group(2), "") + m.group(3), page)
        def attrs(m):
            tag = m.group(0)
            for kind, attr in (("aria", "aria-label"), ("title", "title"), ("ph", "placeholder")):
                k = re.search(r'data-i18n-' + kind + r'="(\w+)"', tag)
                if k and k.group(1) in T:
                    val = esc(T[k.group(1)], quote=True)
                    tag = re.sub(r'\s' + attr + r'="[^"]*"', "", tag)
                    tag = tag.replace(k.group(0), k.group(0) + f' {attr}="{val}"', 1)
            return tag
        page = re.sub(r"<[^>]*data-i18n-(?:aria|title|ph)=[^>]*>", attrs, page)
        page = page.replace('<button class="lang" id="langBtn" type="button">EN</button>',
                            f'<button class="lang" id="langBtn" type="button" lang="en">{esc(T.get("LANG", "English"))}</button>')
        if name == "privacy.html":
            month_pages(out_dir, page, answers, tr, esc)
        if name == "index.html":
            page = page.replace('data-i18n-aria="D0"></nav>', f'data-i18n-aria="D0">{month_links(answers, tr, esc)}</nav>', 1) if months(answers) else page
            base = page
            page = add_faq(prerender_home(base, answers, status, now, tr, esc), T)
            for e in answers:                 # one page per solved puzzle: puzzle-1754.html
                if e.get("word") and e.get("puzzle") is not None and e.get("date"):
                    pp = puzzle_page(base, e, tr, esc, sorted(x["puzzle"] for x in answers if x.get("word") and x.get("puzzle") is not None and x.get("date")))
                    pp = prerender_home(pp, answers, status, now, tr, esc, focus=e)
                    open(os.path.join(out_dir, f"puzzle-{e['puzzle']}.html"), "w", encoding="utf-8").write(pp)
                    made.append((e["puzzle"], e["date"]))
        open(path, "w", encoding="utf-8").write(page)
    return made


def puzzle_page(base: str, e: dict, tr, esc, numbers: list = ()) -> str:
    """The home page, made into one puzzle's own page: its number and date in the title, heading,
    description and structured data, so a search for that day's hints finds it. Never the word."""
    n, iso, he = e["puzzle"], e["date"], he_date(e["date"])
    url = f"{SITE_URL}puzzle-{n}.html"
    title = tr("T5", n=n, date=he)
    p = re.sub(r"<title>.*?</title>", lambda m: f"<title>{esc(title)}</title>", base, count=1)
    desc = (f"רמזים הדרגתיים לחידת סמנטעל #{n} ({he}), מהעדין לחושפני, והתשובה מוסתרת עד שתלחצו. "
            f"הפתרון לסמנטעל מ־{int(iso[8:])}.{int(iso[5:7])}.{iso[:4]}, בלי ספוילרים.")
    p = re.sub(r'<meta name="description" content="[^"]*">', lambda m: f'<meta name="description" content="{esc(desc)}">', p, count=1)
    p = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{url}">', p, count=1)
    p = re.sub(r'<meta property="og:url" content="[^"]*">', f'<meta property="og:url" content="{url}">', p, count=1)
    p = re.sub(r'<meta property="og:title" content="[^"]*">', lambda m: f'<meta property="og:title" content="{esc(title)}">', p, count=1)
    p = re.sub(r'<meta property="og:description" content="[^"]*">', lambda m: f'<meta property="og:description" content="{esc(desc)}">', p, count=1)
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "BreakTheFun · סמנטעל", "item": SITE_URL},
        {"@type": "ListItem", "position": 2, "name": f"סמנטעל #{n}", "item": url}]}
    p = re.sub(r'<script type="application/ld\+json">.*?</script>',
               lambda m: '<script type="application/ld+json">' + json.dumps(crumbs, ensure_ascii=False) + "</script>", p, count=1, flags=re.S)
    p = re.sub(r'<body data-title="T1"[^>]*>', f'<body data-title="T5" data-n="{n}" data-date="{iso}" data-puzzle="{n}">', p, count=1)
    p = re.sub(r'<h1 class="he" data-i18n="P1">[^<]*</h1>',
               f'<h1 class="he" data-i18n="P6" data-n="{n}">{esc(tr("P6", n=n))}</h1>', p, count=1)
    p = re.sub(r'<p class="intro" data-i18n="P2">[^<]*</p>',
               lambda m: f'<p class="intro" data-i18n="P7" data-n="{n}" data-date="{iso}">{esc(tr("P7", n=n, date=he))}</p>', p, count=1)
    p = re.sub(r'(<p class="intro nojs"[^>]*>)[^<]*(</p>)', lambda m: m.group(1) + f"חידה #{n} ({he}). הרמזים כאן למטה. כדי לחשוף את המילה, הפעילו JavaScript." + m.group(2), p, count=1)
    p = re.sub(r'\n  <details class="faq">.*?</details>\n', "", p, count=1, flags=re.S)      # the questions are the home page's own
    p = p.replace('<a href="./" aria-current="page">', '<a href="./">', 1)
    # the day's own facts, and links to the puzzles around it (never the word)
    g, s = e.get("guesses"), (e.get("hints") or {}).get("closest1")
    fact = ""
    if g:
        key = "P8" if s else "P9"
        vals = {"n": n, "g": g, **({"s": f"{s:.2f}"} if s else {})}
        fact = (f'  <p class="intro fact" data-i18n="{key}" ' + " ".join(f'data-{k}="{v}"' for k, v in vals.items())
                + f'>{esc(tr(key, **vals))}</p>\n')
    link = lambda to, key: f'<a href="puzzle-{to}.html" data-i18n="{key}" data-n="{to}">{esc(tr(key, n=to))}</a>'
    before, after = max((x for x in numbers if x < n), default=None), min((x for x in numbers if x > n), default=None)
    links = ([link(before, "P10")] if before else []) + ([link(after, "P11")] if after else []) + [f'<a href="./" data-i18n="P12">{esc(tr("P12"))}</a>']
    week = sorted((x for x in numbers if x not in (n, before, after) and abs(x - n) <= 6), key=lambda x: (abs(x - n), -x))[:4]
    same = lambda to: f'<a href="puzzle-{to}.html" data-i18n="P15" data-n="{to}">{esc(tr("P15", n=to))}</a>'
    near = f'  <nav class="flinks near" aria-label="{esc(tr("P13"))}" data-i18n-aria="P13">{"".join(links)}</nav>\n'
    if week:
        near += (f'  <nav class="flinks near" aria-label="{esc(tr("P14"))}" data-i18n-aria="P14"><span data-i18n="P14">{esc(tr("P14"))}</span>'
                 + "".join(same(x) for x in sorted(week, reverse=True)) + "</nav>\n")
    p = re.sub(r'(<section id="today".*?</section>\n)', lambda m: m.group(1) + fact + near, p, count=1, flags=re.S)
    return p


FULL_MONTHS = "ינואר פברואר מרץ אפריל מאי יוני יולי אוגוסט ספטמבר אוקטובר נובמבר דצמבר".split()


def months(answers: list) -> dict:
    """The solved puzzles of each month, newest first: {"2026-12": [entries]}."""
    out = {}
    for e in sorted((e for e in answers if e.get("word") and e.get("puzzle") is not None and e.get("date")), key=lambda e: e["date"], reverse=True):
        out.setdefault(e["date"][:7], []).append(e)
    return out


def he_month(ym: str) -> str:
    return f"{FULL_MONTHS[int(ym[5:]) - 1]} {ym[:4]}"


def month_links(answers: list, tr, esc, skip: str = "") -> str:
    return "".join(f'<a href="month-{ym}.html" data-i18n="D2" data-month="{ym}">{esc(tr("D2", m=he_month(ym)))}</a>' for ym in months(answers) if ym != skip)


def month_pages(out_dir: str, shell: str, answers: list, tr, esc) -> None:
    """One page per month (month-2026-12.html) listing its puzzles, in the shell of a plain page. Never the word."""
    for ym, days in months(answers).items():
        he, url = he_month(ym), f"{SITE_URL}month-{ym}.html"
        g = [e["guesses"] for e in days if e.get("guesses")]
        vals = {"n": len(days), "g": f"{sum(g) / len(g):.1f}" if g else "–"}
        title = tr("T7", m=he)
        desc = f"פתרונות סמנטעל של {he}: {len(days)} חידות לפי תאריך, עם רמזים הדרגתיים לכל חידה ותשובה מוסתרת, וכמה ניחושים לקח לבוט לפתור כל אחת."
        rows = "".join(
            f'<tr><td><a href="puzzle-{e["puzzle"]}.html" data-i18n="D5" data-date="{e["date"]}">{he_date(e["date"])}</a></td><td class="mono">#{e["puzzle"]}</td>'
            f'<td class="mono">{e.get("guesses") or "–"}</td><td class="mono">{"%.2f" % s if (s := (e.get("hints") or {}).get("closest1")) else "–"}</td></tr>' for e in days)
        head = "".join(f'<th data-i18n="{k}">{esc(tr(k))}</th>' for k in ("H24", "H25", "H26", "D4"))
        more = month_links(answers, tr, esc, skip=ym)
        data = " ".join(f'data-{k}="{v}"' for k, v in vals.items())
        main = (f'<main>\n  <h1 class="he" data-i18n="D2" data-month="{ym}">{esc(tr("D2", m=he))}</h1>\n'
                f'  <p class="intro" data-i18n="D3" data-month="{ym}" {data}>{esc(tr("D3", m=he, **vals))}</p>\n'
                f'  <div class="days month"><table><tr>{head}</tr>{rows}</table></div>\n'
                f'  <nav class="flinks near" aria-label="{esc(tr("D6"))}" data-i18n-aria="D6"><a href="./" data-i18n="P12">{esc(tr("P12"))}</a>{more}</nav>\n  </main>')
        p = re.sub(r"<main>.*?</main>", lambda m: main, shell, count=1, flags=re.S)
        p = re.sub(r"<title>.*?</title>", lambda m: f"<title>{esc(title)}</title>", p, count=1)
        p = re.sub(r'(<meta (?:name|property)="(?:og:)?description" content=")[^"]*', lambda m: m.group(1) + esc(desc), p)
        p = re.sub(r'(<meta property="og:title" content=")[^"]*', lambda m: m.group(1) + esc(title), p, count=1)
        p = p.replace(SITE_URL + "privacy.html", url).replace('data-title="T4"', f'data-title="T7" data-month="{ym}"', 1)
        open(os.path.join(out_dir, f"month-{ym}.html"), "w", encoding="utf-8").write(p)


def static_hints(e: dict, tr, esc) -> str:
    """The same hints the page's script shows, each closed until opened: for visitors (and search
    engines) without JavaScript. Never the word, nor the source links, whose addresses contain it."""
    steps = [(tr("CL_" + c["kind"]), c["he"]) for c in e.get("clues") or []] + [(tr("H17"), str(len(e["word"]))), (tr("H18"), e["word"][0])]
    return "".join(f'<details class="nojs"><summary>{esc(label)}</summary><p>{esc(value)}</p></details>' for label, value in steps)


def add_faq(page: str, T: dict) -> str:
    """The home page's visible questions and answers, also as FAQPage data (word for word the same)."""
    pairs = re.findall(r'<h3 data-i18n="(\w+)">.*?</h3>\s*<p data-i18n="(\w+)">', page)
    faq = {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": "he", "mainEntity": [
        {"@type": "Question", "name": T[q], "acceptedAnswer": {"@type": "Answer", "text": T[a]}} for q, a in pairs if q in T and a in T]}
    data = json.dumps(faq, ensure_ascii=False).replace("<", "\\u003c")
    return page.replace("</head>", f'<script type="application/ld+json">{data}</script>\n</head>', 1) if faq["mainEntity"] else page


def prerender_home(page: str, answers: list, status: dict, now: dt.datetime, tr, esc, focus: dict = None) -> str:
    il = now.astimezone(ZoneInfo("Asia/Jerusalem")).date().isoformat()
    days = {now.astimezone(dt.timezone.utc).date().isoformat(), il}
    entries = sorted((e for e in answers if e.get("date")), key=lambda e: e["date"], reverse=True)
    today = focus if focus is not None else next((e for e in entries if e["date"] in days), None)
    # last run line
    if status and status.get("outcome") and status.get("checked_at"):
        when = dt.datetime.fromisoformat(status["checked_at"].replace("Z", "+00:00"))
        w = when.astimezone(ZoneInfo("Asia/Jerusalem"))
        at = f"{w.day} ב{HE_MONTHS[w.month - 1]}, {w:%H:%M}"
        words = {"solved": "H39", "already_solved": "H40", "not_solved": "H41", "error": "H42"}
        cls = "bad" if status["outcome"] == "error" else "warn" if status["outcome"] == "not_solved" else "ok"
        line = esc(tr("H38", at=at, what=tr(words.get(status["outcome"], "H42"))))
        page = page.replace('<div class="status" id="status" hidden></div>',
                            f'<div class="status {cls}" id="status"><span class="dot"></span><span>{line}</span></div>')
    # today's card: details and face-down tiles, never the word
    if today and today.get("word"):
        meta = (f'<span>{esc(tr("H8"))} <strong>#{today.get("puzzle")}</strong></span><span>{he_date(today["date"])}</span>'
                + (f'<span>{esc(tr("H9", time=today["solved_at"][11:16]))}</span>' if today.get("solved_at") else ""))
        n = len(today.get("clues") or []) + 2
        tiles = "".join(f'<span class="tile" style="--i:{i}" aria-hidden="true"><span class="front"></span><span class="back">?</span></span>' for i in range(4))
        body = (f'<div class="word" lang="he"><div class="tiles-row" style="--n:4">{tiles}</div><span class="sr">{esc(tr("U1"))}</span></div>'
                f'<div class="revealbar"><button class="ghost">{esc(tr("H10"))}</button><button class="ghost">{esc(tr("H12"))}</button></div>'
                f'<div class="hints" data-nosnippet><div class="hinthead"><b>{esc(tr("U2"))}</b><div class="dots" aria-hidden="true">{"<i></i>" * n}</div></div>'
                f'<ol class="hintlist"></ol><button>{esc(tr("H13", n=n))}</button>{static_hints(today, tr, esc)}</div>')
    else:
        meta = f'<span>{he_date(il)}</span>'
        body = f'<div class="pending"><div class="tag">{esc(tr("H34"))}</div><div class="big">--:--:--</div></div>'
    page = re.sub(r'<section id="today" class="today hidden"([^>]*)>\s*<div class="meta" id="meta"[^>]*>[^<]*</div>\s*<div id="body"></div>',
                  lambda m: f'<section id="today" class="today hidden"{m.group(1)}>\n    <div class="meta" id="meta">{meta}</div>\n    <div id="body">{body}</div>', page)
    # archive rows: date, puzzle, guesses; the word cell stays blank until the script fills it
    rows = [f"<tr><th>{esc(tr('H24'))}</th><th>{esc(tr('H25'))}</th><th>{esc(tr('H26'))}</th><th>{esc(tr('H27'))}</th></tr>"]
    for e in entries:
        if e is today:
            continue
        cell = (f'<span class="aw" role="button" tabindex="0" aria-label="{esc(tr("H28"))}">•••••</span>' if e.get("word")
                else f'<span class="tag">{esc(tr("H32"))}</span>')
        day = (f'<a href="puzzle-{e.get("puzzle")}.html">{he_date(e["date"])}</a>' if e.get("word") and e.get("puzzle") is not None
               else he_date(e["date"]))
        rows.append(f'<tr id="{e.get("puzzle")}"><td>{day}</td><td class="mono">#{e.get("puzzle")}</td>'
                    f'<td class="mono">{e.get("guesses") if e.get("guesses") is not None else "–"}</td><td>{cell}</td></tr>')
    archive = f"<table>{''.join(rows)}</table>" if len(rows) > 1 else f'<div class="empty">{esc(tr("H33"))}</div>'
    page = re.sub(r'(<div id="archive"[^>]*>).*?</div></div>', lambda m: f'{m.group(1)}{archive}</div>', page, count=1, flags=re.S)
    return page


def version_assets(out_dir: str) -> str:
    """Name scripts, styles and the word model after a short hash of their contents (file.js?v=hash),
    and the offline cache after all of them, so returning visitors always get the new files after a
    deploy and keep the old ones until then. Returns the cache name."""
    import hashlib

    def h(*names):
        d = hashlib.sha256()
        for n in names:
            with open(os.path.join(out_dir, n), "rb") as f:
                d.update(f.read())
        return d.hexdigest()[:10]

    split_i18n(out_dir)
    assets = [a for a in ("style.css", "common.js", "i18n.he.js", "i18n.en.js", "explain.js", "calc.js", "calc.css", "stats.css", "llm.js", "llm.css", "fonts/fonts.css", "manifest.webmanifest")
              if os.path.exists(os.path.join(out_dir, a))]
    model = h("model/words.txt", "model/vecs.bin") if os.path.exists(os.path.join(out_dir, "model", "vecs.bin")) else ""
    calc = os.path.join(out_dir, "calc.js")     # the calculator's script fetches the model itself
    if model and os.path.exists(calc):
        js = open(calc, encoding="utf-8").read()
        for f in ("words.txt", "vecs.bin"):
            js = js.replace(f'fetch("model/{f}")', f'fetch("model/{f}?v={model}")')
        open(calc, "w", encoding="utf-8").write(js)
    ver = {a: h(a) for a in assets}
    pages = [p for p in os.listdir(out_dir) if p.endswith(".html") and not p.startswith("google")]
    he_js, en_js = f"i18n.he.js?v={ver.get('i18n.he.js', '')}", f"i18n.en.js?v={ver.get('i18n.en.js', '')}"
    # the language was settled by the first script in <head> (<html lang>): fetch that file early, then
    # run it exactly where i18n.js used to be, before common.js
    pick = f'(document.documentElement.lang==="en"?"{en_js}":"{he_js}")'
    early = f'<script>(function(){{var l=document.createElement("link");l.rel="preload";l.as="script";l.href={pick};document.head.appendChild(l)}})()</script>\n</head>'
    load = f"<script>document.write('<script src=\"'+{pick}+'\"><\\/script>')</script>"
    for p in pages:
        path = os.path.join(out_dir, p)
        page = open(path, encoding="utf-8").read()
        if re.search(r'<script src="i18n\.js(?:\?v=[^"]*)?"></script>', page):
            page = re.sub(r'<script src="i18n\.js(?:\?v=[^"]*)?"></script>', lambda m: load, page, count=1)
            page = page.replace("</head>", early, 1)
        for a, v in ver.items():
            page = re.sub(r'((?:src|href)=")' + re.escape(a) + r'(?:\?v=[^"]*)?"', lambda m: f'{m.group(1)}{a}?v={v}"', page)
        if model:
            for f in ("words.txt", "vecs.bin"):
                page = page.replace(f'fetch("model/{f}")', f'fetch("model/{f}?v={model}")')
                page = page.replace(f'href="model/{f}"', f'href="model/{f}?v={model}"')   # early download
        else:
            page = re.sub(r'<link rel="preload" href="model/[^"]*" as="fetch" crossorigin>\n', "", page)
        open(path, "w", encoding="utf-8").write(page)
    # not the pages: they change every night (new puzzle) and are always fetched fresh anyway, while a
    # new cache name would make every visitor download the 5 MB word model again
    cache = "btf-" + hashlib.sha256((json.dumps(ver, sort_keys=True) + model).encode()).hexdigest()[:10]
    sw = os.path.join(out_dir, "sw.js")
    if os.path.exists(sw):
        js = open(sw, encoding="utf-8").read()
        js = re.sub(r'const CACHE = "[^"]*";', f'const CACHE = "{cache}";', js, count=1)
        for a, v in ver.items():
            js = js.replace(f'"{a}"', f'"{a}?v={v}"')
        open(sw, "w", encoding="utf-8").write(js)
    return cache


def inline_css(out_dir: str) -> None:
    """Put the styles into the pages themselves, so nothing is left to download before a page first
    shows. (GitHub Pages lets browsers keep a file for 10 minutes only, so separate files save little.)"""
    import re
    def css(m):
        text = open(os.path.join(out_dir, m.group(1)), encoding="utf-8").read()
        folder = os.path.dirname(m.group(1))
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        text = re.sub(r"\s*\n\s*", "\n", text).strip()
        return "<style>\n" + (text.replace("url(./", f"url({folder}/") if folder else text) + "\n</style>"
    for name in os.listdir(out_dir):
        if name.endswith(".html") and not name.startswith("google"):
            path = os.path.join(out_dir, name)
            page = open(path, encoding="utf-8").read()
            page = re.sub(r'<link rel="stylesheet" href="([^":?]+\.css)">', css, page)
            open(path, "w", encoding="utf-8").write(page)
    sw = os.path.join(out_dir, "sw.js")
    if os.path.exists(sw):                # the offline copy doesn't need the separate files either
        js = open(sw, encoding="utf-8").read()
        open(sw, "w", encoding="utf-8").write(re.sub(r'"[\w/]+\.css",\s*', "", js))


def add_csp(out_dir: str) -> None:
    """A Content-Security-Policy for each page: only this site's own scripts run, plus the page's
    own inline scripts by their exact hash, so injected script could not run. (GitHub Pages can't
    send headers, so it goes in a <meta> tag; built last, after every page is final.)"""
    import base64, hashlib, re
    for name in os.listdir(out_dir):
        if not name.endswith(".html") or name.startswith("google"):
            continue
        path = os.path.join(out_dir, name)
        page = open(path, encoding="utf-8").read()
        inline = re.findall(r"<script(?![^>]*\bsrc=)(?![^>]*application/ld\+json)[^>]*>(.*?)</script>", page, re.S)
        hashes = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(x.encode("utf-8")).digest()).decode() + "'"
                          for x in inline)
        policy = ("default-src 'self'; script-src 'self' " + hashes + "; style-src 'self' 'unsafe-inline'; "
                  "img-src 'self' data:; font-src 'self'; connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
                  "object-src 'none'; base-uri 'self'; form-action 'self'")
        page = page.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="'
                            + policy + '">\n<meta name="referrer" content="strict-origin-when-cross-origin">', 1)
        open(path, "w", encoding="utf-8").write(page)


HINT_DAYS = 2   # the light archive keeps written hints for the newest days only


def light_archive(records: list) -> list:
    """The archive without the written hints of older days. The home page shows hints only for
    today (the newest two days cover the hours when Israel's date and the game's differ), the
    calculator and the extension never show them, and each puzzle page adds its own (data/clues/)."""
    newest = {e.get("date") for e in sorted(records, key=lambda e: e.get("date", ""), reverse=True)[:HINT_DAYS]}
    return [e if e.get("date") in newest else {k: v for k, v in e.items() if k != "clues"} for e in records]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="?", default="site")
    ap.add_argument("out", nargs="?", default="_site")
    ap.add_argument("--status", help="status.json written by semantle_solver.py --status")
    ap.add_argument("--outcome", default="", help="the solve step's outcome in the workflow")
    ap.add_argument("--no-calc-model", action="store_true", help="skip the calculator's word model")
    ap.add_argument("--top-cache", default="", help="folder that keeps each day's top-1000 list between runs")
    args = ap.parse_args()

    if os.path.exists(args.out):
        shutil.rmtree(args.out)
    shutil.copytree(args.src, args.out)
    now = dt.datetime.now(dt.timezone.utc)

    try:
        with open(os.path.join(args.src, "data", "answers.json"), encoding="utf-8") as f:
            records = json.load(f)
    except (OSError, ValueError):
        records = []
    solved = sorted((e for e in records if e.get("word")), key=lambda e: e.get("date", ""), reverse=True)
    latest = solved[0] if solved else {}

    # what the last run did, shown on the page
    status = None
    if args.status and os.path.exists(args.status):
        with open(args.status, encoding="utf-8") as f:
            status = json.load(f)
    if args.outcome == "failure" and (not status or status.get("outcome") in (None, "error")):
        status = {**(status or {}), "outcome": "error",
                  "message": (status or {}).get("message") or "The last run failed; the next one will retry."}
    if status:
        status.setdefault("checked_at", now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        with open(os.path.join(args.out, "data", "status.json"), "w", encoding="utf-8") as f:
            json.dump(status, f, ensure_ascii=False)

    for name in os.listdir(args.out):
        if name.endswith(".html"):
            path = os.path.join(args.out, name)
            with open(path, encoding="utf-8") as f:
                html = f.read()
            html = (html.replace("{{PUZZLE}}", str(latest.get("puzzle") or "?"))
                        .replace("{{DATE}}", latest.get("date", "-"))
                        .replace("{{DAY}}", ".".join(str(int(x)) for x in reversed(latest["date"].split("-"))) if latest.get("date") else "-")
                        .replace("{{UPDATED}}", now.strftime("%Y-%m-%dT%H:%M:%SZ")))
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)

    # RSS: one item per cracked puzzle, spoiler-free (the word is behind the link)
    items = []
    for e in solved[:30]:
        when = dt.datetime.fromisoformat((e.get("solved_at") or e["date"] + "T00:00:00Z").replace("Z", "+00:00"))
        n = e.get("guesses")
        title = f"סמנטעל #{e.get('puzzle')}: " + (f"פוצח ב־{n} ניחושים" if n else "המילה מחכה לכם באתר")
        items.append(
            "  <item>\n"
            f"   <title>{escape(title)}</title>\n"
            f"   <link>{SITE_URL}#{e.get('puzzle')}</link>\n"
            f"   <guid isPermaLink=\"false\">breakthefun-semantle-{e.get('puzzle')}</guid>\n"
            f"   <pubDate>{format_datetime(when)}</pubDate>\n"
            "   <description>The word is on the site, hidden until you click.</description>\n"
            "  </item>")
    with open(os.path.join(args.out, "feed.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0">\n <channel>\n'
                "  <title>BreakTheFun · סמנטעל</title>\n"
                f"  <link>{SITE_URL}</link>\n"
                "  <description>Hebrew Semantle, cracked automatically every night.</description>\n"
                "  <language>he</language>\n"
                f"  <lastBuildDate>{format_datetime(now)}</lastBuildDate>\n"
                + "\n".join(items) + "\n </channel>\n</rss>\n")

    if not args.no_calc_model:
        build_calc_model(args.out, solved, top_cache=args.top_cache)
    pages = prerender(args.out, records, status or {}, now)
    import share_cards
    for n in share_cards.make(args.out, records):        # the picture shown when this puzzle's link is shared
        path = os.path.join(args.out, f"puzzle-{n}.html")
        if os.path.exists(path):
            page = open(path, encoding="utf-8").read()
            open(path, "w", encoding="utf-8").write(page.replace("/icons/og-card.png", f"/icons/day/{n}.png"))
    with open(os.path.join(args.out, "data", "days.json"), "w", encoding="utf-8") as f:
        json.dump(light_archive(records), f, ensure_ascii=False, separators=(",", ":"))
    os.makedirs(os.path.join(args.out, "data", "clues"), exist_ok=True)
    for e in records:                # each puzzle page reads its own day's hints
        if e.get("puzzle") and e.get("clues"):
            with open(os.path.join(args.out, "data", "clues", f"{e['puzzle']}.json"), "w", encoding="utf-8") as f:
                json.dump(e["clues"], f, ensure_ascii=False, separators=(",", ":"))
    newest_day = max((d for _, d in pages), default=now.date().isoformat())
    by_month = [(f"{SITE_URL}month-{ym}.html", days[0]["date"], "daily" if i == 0 else "never") for i, (ym, days) in enumerate(months(records).items())]
    # the home page changes the moment the word is solved, so it says exactly when. The nightly notice
    # to Bing and Yandex sends the first seven addresses, so what changes daily comes first.
    home_time = latest.get("solved_at") if latest.get("date") == newest_day else None
    urls = [(SITE_URL, home_time or newest_day, "daily"), (SITE_URL + "stats.html", newest_day, "daily")] + by_month[:1]
    urls += [(f"{SITE_URL}puzzle-{n}.html", d, "never") for n, d in sorted(pages, key=lambda x: x[1], reverse=True)]
    urls += by_month[1:] + [(SITE_URL + n, None, f) for n, f in (("calc.html", "monthly"), ("opening-words.html", "monthly"), ("llm.html", "monthly"), ("privacy.html", "yearly"))]
    # lastmod only where it is a real date (a wrong one is worse than none)
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               + "".join(f"  <url><loc>{loc}</loc>" + (f"<lastmod>{mod}</lastmod>" if mod else "") + f"<changefreq>{freq}</changefreq></url>\n"
                         for loc, mod, freq in urls) + "</urlset>\n")
    # twice: Search Console kept answering "could not be read" for a valid sitemap.xml, and a new name
    # makes Google fetch it afresh
    for name in ("sitemap.xml", "pages-sitemap.xml"):
        with open(os.path.join(args.out, name), "w", encoding="utf-8") as f:
            f.write(sitemap)
    inline_css(args.out)
    print("Offline cache:", version_assets(args.out))
    add_csp(args.out)
    open(os.path.join(args.out, ".nojekyll"), "w").close()
    print(f"Built {args.out}: latest puzzle #{latest.get('puzzle')} ({latest.get('date')}), "
          f"status: {(status or {}).get('outcome')}")


if __name__ == "__main__":
    main()
