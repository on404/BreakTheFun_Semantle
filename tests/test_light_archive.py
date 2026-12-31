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


def test_a_puzzle_page_reads_its_own_hints_only():
    page = open(os.path.join(ROOT, "site", "index.html"), encoding="utf-8").read()
    assert "data/clues/${own}.json" in page and "data/answers.json" not in page


def test_the_model_warning_needs_more_than_two_scores():
    import check_data
    usual = [{"model_error": 2.3, "guesses": 6}] * 6
    assert check_data.warnings([{"model_error": 5.4, "guesses": 2}] + usual) == []
    assert check_data.warnings([{"model_error": 14.0, "guesses": 2}] + usual)
    assert check_data.warnings([{"model_error": 5.4, "guesses": 7}] + usual)


def test_the_list_of_days_scrolls_in_its_own_box():
    page = open(os.path.join(ROOT, "site", "stats.html"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "site", "style.css"), encoding="utf-8").read()
    assert 'id="table" class="days" role="region"' in page and 'tabindex="0"' in page      # reachable by keyboard
    home = open(os.path.join(ROOT, "site", "index.html"), encoding="utf-8").read()
    assert 'id="archive" class="days" role="region"' in home
    assert ".days { max-height:" in css and "overflow-y: auto" in css


def test_search_engines_see_the_words_people_search_for():
    page = open(os.path.join(ROOT, "site", "index.html"), encoding="utf-8").read()
    title = page[page.index("<title>"):page.index("</title>")]
    assert all(w in title for w in ("סמנטעל היום", "רמז", "תשובה", "פתרון"))


def test_puzzle_pages_link_to_their_neighbours():
    base = '<title>x</title><body data-title="T1"><section id="today" class="today hidden"></section>\n'
    tr = lambda k, **p: k + "".join(f" {v}" for v in p.values())
    e = {"puzzle": 5, "date": "2026-12-01", "word": "סודי", "guesses": 4}
    page = build_site.puzzle_page(base, e, tr, str, [2, 5, 6])
    assert 'href="puzzle-2.html"' in page and 'href="puzzle-6.html"' in page and 'data-g="4"' in page and "סודי" not in page
    assert "puzzle-" not in build_site.puzzle_page(base, e, tr, str, [5]).split("</section>")[1]


def test_styles_are_inside_the_pages(tmp_path):
    (tmp_path / "fonts").mkdir()
    (tmp_path / "fonts" / "fonts.css").write_text("/* c */\n@font-face { src: url(./a.woff2); }", encoding="utf-8")
    (tmp_path / "sw.js").write_text('const SHELL = ["./", "fonts/fonts.css", "common.js"];', encoding="utf-8")
    (tmp_path / "a.html").write_text('<head><link rel="stylesheet" href="fonts/fonts.css"></head>', encoding="utf-8")
    build_site.inline_css(str(tmp_path))
    page = (tmp_path / "a.html").read_text(encoding="utf-8")
    assert "stylesheet" not in page and "url(fonts/a.woff2)" in page and "/* c */" not in page
    assert (tmp_path / "sw.js").read_text(encoding="utf-8") == 'const SHELL = ["./", "common.js"];'


def test_every_page_links_to_the_channel_the_posts_go_to():
    import notify
    for name in ("index", "calc", "stats", "llm", "privacy"):
        page = open(os.path.join(ROOT, "site", f"{name}.html"), encoding="utf-8").read()
        assert f'href="https://t.me/{notify.CHANNEL}"' in page, name


def test_hints_are_in_the_page_itself_but_never_the_word_or_its_links():
    tr = lambda k, **p: k
    e = {"word": "סודי", "clues": [{"kind": "definition", "he": "דבר ש<אין> לספר", "src": "https://he.wiktionary.org/wiki/סודי"}]}
    from html import escape
    html = build_site.static_hints(e, tr, escape)
    assert html.count('<details class="nojs">') == 3 and "דבר ש&lt;אין&gt; לספר" in html
    assert "סודי" not in html and "wiktionary" not in html


def test_the_home_page_questions_are_also_structured_data():
    import json, re
    T = {"Q1": "מה </script>?", "Q2": "זה."}
    page = build_site.add_faq('<head></head><h3 data-i18n="Q1">x</h3>\n    <p data-i18n="Q2">y</p>', T)
    data = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    assert len(data) == 1
    q = json.loads(data[0])["mainEntity"][0]
    assert q["name"] == T["Q1"] and q["acceptedAnswer"]["text"] == T["Q2"]


def test_month_pages_list_their_puzzles_and_never_the_word(tmp_path):
    shell = '<title>x</title><body data-auto data-title="T4"><main>old</main>'
    days = [{"puzzle": 7, "date": "2027-01-01", "word": "סודי", "guesses": 3}, {"puzzle": 6, "date": "2026-12-31", "word": "כמוס", "guesses": 4},
            {"puzzle": 5, "date": "2026-12-30", "word": "חסוי", "guesses": 2}]
    build_site.month_pages(str(tmp_path), shell, days, lambda k, **p: k + "".join(f" {v}" for v in p.values()), str)
    dec = (tmp_path / "month-2026-12.html").read_text(encoding="utf-8")
    assert "puzzle-6.html" in dec and "puzzle-5.html" in dec and "puzzle-7.html" not in dec and "month-2027-01.html" in dec
    assert "דצמבר 2026" in dec and 'data-g="3.0"' in dec and not any(w in dec for w in ("סודי", "כמוס", "חסוי"))
