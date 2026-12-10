#!/usr/bin/env python3
"""
Builds the website for GitHub Pages: copies site/ to _site/, fills in the latest puzzle
number/date in the HTML (spoiler-free: never the word), and writes data/status.json (what
the last run did), feed.xml (RSS) and sitemap.xml.

    python build_site.py site _site [--status status.json] [--outcome success|failure]
"""
import argparse
import datetime as dt
import json
import os
import shutil
import struct
from email.utils import format_datetime
from xml.sax.saxutils import escape

SITE_URL = "https://on404.github.io/BreakTheFun_Semantle/"
CALC_WORDS = 50000  # words in the calculator's in-browser model (the most common ones)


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
    page = open(os.path.join(out_dir, "calc.html"), encoding="utf-8").read()
    example_words = set(re.findall(r"[א-ת]{2,}", " ".join(re.findall(r"EXAMPLES = \[(.*?)\];", page, re.S)
                                                         + re.findall(r'placeholder="([^"]*)"', page))))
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
                        .replace("{{UPDATED}}", now.strftime("%Y-%m-%dT%H:%M:%SZ")))
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)

    # RSS: one item per cracked puzzle, spoiler-free (the word is behind the link)
    items = []
    for e in solved[:30]:
        when = dt.datetime.fromisoformat((e.get("solved_at") or e["date"] + "T00:00:00Z").replace("Z", "+00:00"))
        n = e.get("guesses")
        title = f"סמנטעל #{e.get('puzzle')}: " + (f"פוצח ב-{n} ניחושים" if n else "המילה מחכה לכם באתר")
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

    with open(os.path.join(args.out, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                f"  <url><loc>{SITE_URL}</loc><lastmod>{now.date().isoformat()}</lastmod>"
                "<changefreq>daily</changefreq></url>\n"
                f"  <url><loc>{SITE_URL}calc.html</loc><lastmod>{now.date().isoformat()}</lastmod>"
                "<changefreq>monthly</changefreq></url>\n"
                f"  <url><loc>{SITE_URL}stats.html</loc><lastmod>{now.date().isoformat()}</lastmod>"
                "<changefreq>daily</changefreq></url>\n</urlset>\n")
    if not args.no_calc_model:
        build_calc_model(args.out, solved, top_cache=args.top_cache)
    add_csp(args.out)
    open(os.path.join(args.out, ".nojekyll"), "w").close()
    print(f"Built {args.out}: latest puzzle #{latest.get('puzzle')} ({latest.get('date')}), "
          f"status: {(status or {}).get('outcome')}")


if __name__ == "__main__":
    main()
