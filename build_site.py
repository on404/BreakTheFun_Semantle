#!/usr/bin/env python3
"""
Builds the website for GitHub Pages: copies SRC to OUT, fills in the latest puzzle
number/date in index.html (spoiler-free: never the word), and writes sitemap.xml.

    python build_site.py site _site

To verify the site in Google Search Console with the "HTML file" method, put the
google<...>.html file you get from Google into site/ and it is published as is.
"""
import datetime as dt
import json
import os
import shutil
import sys

SITE_URL = "https://on404.github.io/BreakTheFun_Semantle/"


def main(src: str, out: str) -> None:
    if os.path.exists(out):
        shutil.rmtree(out)
    shutil.copytree(src, out)

    try:
        with open(os.path.join(src, "data", "answers.json"), encoding="utf-8") as f:
            records = [e for e in json.load(f) if e.get("word")]
    except (OSError, ValueError):
        records = []
    latest = max(records, key=lambda e: e.get("date", ""), default={})
    now = dt.datetime.now(dt.timezone.utc)

    path = os.path.join(out, "index.html")
    with open(path, encoding="utf-8") as f:
        html = f.read()
    html = (html.replace("{{PUZZLE}}", str(latest.get("puzzle") or "?"))
                .replace("{{DATE}}", latest.get("date", "-"))
                .replace("{{UPDATED}}", now.strftime("%Y-%m-%dT%H:%M:%SZ")))
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

    with open(os.path.join(out, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                f"  <url><loc>{SITE_URL}</loc><lastmod>{now.date().isoformat()}</lastmod>"
                "<changefreq>daily</changefreq></url>\n</urlset>\n")
    with open(os.path.join(out, ".nojekyll"), "w"):
        pass
    print(f"Built {out}: latest puzzle #{latest.get('puzzle')} ({latest.get('date')})")


if __name__ == "__main__":
    main(*(sys.argv[1:3] if len(sys.argv) >= 3 else ("site", "_site")))
