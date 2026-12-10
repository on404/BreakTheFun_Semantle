#!/usr/bin/env python3
"""
Builds the website for GitHub Pages: copies site/ to _site/, fills in the latest puzzle
number/date in the HTML (spoiler-free: never the word), and writes data/status.json (what
the last run did), feed.xml (RSS) and sitemap.xml.

    python build_site.py site _site [--status status.json] [--outcome success|failure]

To verify the site in Google Search Console with the "HTML file" method, put the
google<...>.html file you get from Google into site/ and it is published as is.
"""
import argparse
import datetime as dt
import json
import os
import shutil
from email.utils import format_datetime
from xml.sax.saxutils import escape

SITE_URL = "https://on404.github.io/BreakTheFun_Semantle/"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="?", default="site")
    ap.add_argument("out", nargs="?", default="_site")
    ap.add_argument("--status", help="status.json written by semantle_solver.py --status")
    ap.add_argument("--outcome", default="", help="the solve step's outcome in the workflow")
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
        title = f"סמנטעל #{e.get('puzzle')}: " + (f"נפתר ב-{n} ניחושים" if n else "המילה זמינה באתר")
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
                f"  <url><loc>{SITE_URL}stats.html</loc><lastmod>{now.date().isoformat()}</lastmod>"
                "<changefreq>daily</changefreq></url>\n</urlset>\n")
    open(os.path.join(args.out, ".nojekyll"), "w").close()
    print(f"Built {args.out}: latest puzzle #{latest.get('puzzle')} ({latest.get('date')}), "
          f"status: {(status or {}).get('outcome')}")


if __name__ == "__main__":
    main()
