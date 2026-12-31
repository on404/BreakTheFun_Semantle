"""The built website in a real browser: every page, in Hebrew and English, light and dark.

  - no accessibility problems (axe-core: WCAG 2.1 A/AA and best practices)
  - no script errors and nothing blocked by the page's security policy
  - each page stays within its download budget on a first visit (the 5 MB word model aside),
    and never needs the "rest" half of a font (see site/fonts/fonts.css)

Each page is opened once, with its real security policy in force; axe-core is served from the
test site itself so the policy allows it. Needs Playwright with Chromium and axe-core (CI installs both). Without them this file is
skipped, unless REQUIRE_BROWSER_CHECKS=1 (set in CI), which turns a skip into a failure.
"""
import asyncio, functools, glob, http.server, os, re, subprocess, sys, threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRED = os.environ.get("REQUIRE_BROWSER_CHECKS") == "1"
AXE = os.environ.get("AXE_JS") or os.path.join(ROOT, "node_modules", "axe-core", "axe.min.js")
BUDGET_KB = {"": 180, "calc.html": 300, "stats.html": 180, "privacy.html": 130, "opening-words.html": 145, "month": 145, "llm.html": 180, "puzzle": 180}


def need(ok, why):
    if not ok:
        (pytest.fail if REQUIRED else pytest.skip)(why)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    try:
        import playwright.async_api  # noqa: F401  (only checking it is installed)
    except ImportError:
        need(False, "Playwright is not installed")
    need(os.path.exists(AXE), f"axe-core not found at {AXE}")
    out = str(tmp_path_factory.mktemp("site"))
    status = tmp_path_factory.mktemp("run") / "status.json"     # as the nightly build has
    status.write_text('{"outcome": "already_solved", "checked_at": "2026-12-10T00:05:00Z", "message": ""}')
    r = subprocess.run([sys.executable, "build_site.py", "site", out, "--status", str(status)],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    need(os.path.exists(os.path.join(out, "model", "vecs.bin")), "no word model here, so the calculator can't load")
    import shutil
    shutil.copy(AXE, os.path.join(out, "_axe.min.js"))       # same origin: allowed by script-src 'self'
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=out)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    newest = max(glob.glob(os.path.join(out, "puzzle-*.html")), key=lambda p: int(re.search(r"(\d+)", os.path.basename(p)).group(1)))
    yield f"http://127.0.0.1:{srv.server_address[1]}/", ["", "calc.html", "stats.html", "llm.html", "privacy.html", "opening-words.html", os.path.basename(sorted(glob.glob(os.path.join(out, "month-*.html")))[-1]), os.path.basename(newest)]
    srv.shutdown()


async def visit(browser, url, page, lang, theme):
    """Open a page as a first-time visitor; returns (problems, axe findings, downloads)."""
    ctx = await browser.new_context(service_workers="block")
    pg = await ctx.new_page()
    problems, got = [], []
    pg.on("pageerror", lambda e: problems.append(f"script error: {e}"))
    pg.on("console", lambda m: m.type == "error" and problems.append(f"console: {m.text[:200]}"))

    async def body(r):
        try:
            got.append((r.url, len(await r.body())))
        except Exception:
            pass
    pg.on("response", lambda r: asyncio.ensure_future(body(r)))
    await pg.add_init_script(f"localStorage.setItem('lang','{lang}');localStorage.setItem('theme','{theme}');"
                             "document.addEventListener('securitypolicyviolation',e=>console.error('CSP blocked '+e.blockedURI))")
    await pg.goto(url + page)
    if page == "calc.html":
        await pg.wait_for_selector("#loadBar", state="detached", timeout=60000)
    if page == "":                       # the home page with a hint open and the word shown
        await pg.click(".hints > button")
        await pg.click(".revealbar button >> nth=0")
    await pg.wait_for_timeout(800)
    page_bytes = list(got)                       # what the page itself downloaded, before axe
    await pg.add_script_tag(url=url + "_axe.min.js")
    r = await pg.evaluate("axe.run(document, {runOnly: ['wcag2a','wcag2aa','wcag21aa','best-practice']})")
    axe = [f"axe {v['id']} ({v['impact']}): {v['help']} at {[n['target'][0] for n in v['nodes'][:3]]}" for v in r["violations"]]
    await ctx.close()
    return problems, axe, page_bytes


@pytest.fixture(scope="module")
def results(site):
    """Every page in both languages and themes, opened once: (problems, accessibility findings)."""
    from playwright.async_api import async_playwright
    url, pages = site

    async def main():
        found, axe_found = [], []
        async with async_playwright() as p:
            try:
                browser = await p.chromium.launch()
            except Exception as e:
                need(False, f"Chromium not available: {e}")
            for theme in ("light", "dark"):
                for lang in ("he", "en"):
                    for page in pages:
                        problems, axe, got = await visit(browser, url, page, lang, theme)
                        where = f"{page or 'home'} ({lang}, {theme})"
                        found += [f"{where}: {x}" for x in problems]
                        axe_found += [f"{where}: {x}" for x in axe]
                        if theme == "light":
                            kb = sum(n for u, n in got if "/model/vecs" not in u and "/model/words" not in u) / 1024
                            cap = BUDGET_KB["puzzle" if page.startswith("puzzle") else "month" if page.startswith("month") else page]
                            if kb > cap:
                                found.append(f"{where}: {kb:.0f} KB on a first visit, budget {cap} KB")
                            found += [f"{where}: loaded {u.split('/')[-1].split('?')[0]}" for u, _ in got if "-rest.woff2" in u]
            await browser.close()
        return found, axe_found
    return asyncio.run(main())


def test_pages_work_and_stay_light(results):
    """Real security policy in force: no errors, nothing blocked, within budget."""
    assert not results[0], "\n".join(results[0])


def test_pages_are_accessible(results):
    assert not results[1], "\n".join(results[1])


def test_the_calculator_bar_empties_for_the_next_word(site):
    """Enter (or the button) empties the bar and keeps the result, also while the model is still loading."""
    from playwright.async_api import async_playwright
    url, _ = site

    async def main():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            pg = await (await b.new_context(service_workers="block")).new_page()
            errors, gate = [], asyncio.Event()
            pg.on("pageerror", lambda e: errors.append(str(e)))
            async def hold(route):
                await gate.wait()
                await route.continue_()
            await pg.route("**/model/vecs.bin*", hold)
            await pg.goto(url + "calc.html")
            bar, msg = pg.locator("#expr"), pg.locator("#msg")
            await bar.fill("כלב")
            await bar.press("Enter")
            assert await bar.input_value() == ""
            await bar.type("חת")                                   # typing the next word when the model arrives
            gate.set()
            await pg.wait_for_selector("#loadBar", state="detached", timeout=60000)
            assert await bar.input_value() == "חת" and "כלב" in await msg.inner_text()
            await bar.type("ול")
            await bar.press("Enter")
            assert await bar.input_value() == "" and "חתול" in await msg.inner_text()
            assert await pg.evaluate("document.activeElement.id") == "expr"
            await pg.click("#incl")                                 # these redo the same word, not the empty bar
            await pg.click("#revealBtn")
            assert "חתול" in await msg.inner_text() and await pg.locator("#results li.typed").count() == 1
            await bar.fill("כלבבבב")
            await pg.click("#form button")
            assert await bar.input_value() == "" and "כלבבבב" in await msg.inner_text()
            await b.close()
            return errors
    assert asyncio.run(main()) == []
