"""The built website in a real browser: every page, in Hebrew and English, light and dark.

  - no accessibility problems (axe-core: WCAG 2.1 A/AA and best practices)
  - no script errors and nothing blocked by the page's security policy
  - each page stays within its download budget on a first visit (the 5 MB word model aside),
    and never needs the "rest" half of a font (see site/fonts/fonts.css)

Needs Playwright with Chromium and axe-core (CI installs both). Without them this file is
skipped, unless REQUIRE_BROWSER_CHECKS=1 (set in CI), which turns a skip into a failure.
"""
import asyncio, functools, glob, http.server, os, re, subprocess, sys, threading

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRED = os.environ.get("REQUIRE_BROWSER_CHECKS") == "1"
AXE = os.environ.get("AXE_JS") or os.path.join(ROOT, "node_modules", "axe-core", "axe.min.js")
BUDGET_KB = {"": 180, "calc.html": 300, "stats.html": 180, "privacy.html": 120, "puzzle": 180}


def need(ok, why):
    if not ok:
        (pytest.fail if REQUIRED else pytest.skip)(why)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    try:
        import playwright.async_api  # noqa: F401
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
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=out)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    newest = max(glob.glob(os.path.join(out, "puzzle-*.html")), key=lambda p: int(re.search(r"(\d+)", os.path.basename(p)).group(1)))
    yield f"http://127.0.0.1:{srv.server_address[1]}/", ["", "calc.html", "stats.html", "privacy.html", os.path.basename(newest)]
    srv.shutdown()


async def visit(browser, url, page, lang, theme, axe_js=None):
    """Open a page as a first-time visitor; returns (problems, downloaded bytes, files)."""
    ctx = await browser.new_context(service_workers="block", bypass_csp=bool(axe_js))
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
    if axe_js:
        await pg.add_script_tag(content=axe_js)
        r = await pg.evaluate("axe.run(document, {runOnly: ['wcag2a','wcag2aa','wcag21aa','best-practice']})")
        for v in r["violations"]:
            problems.append(f"axe {v['id']} ({v['impact']}): {v['help']} at {[n['target'][0] for n in v['nodes'][:3]]}")
    await ctx.close()
    return problems, got


def check_all(site, axe: bool):
    from playwright.async_api import async_playwright
    url, pages = site
    axe_js = open(AXE, encoding="utf-8").read() if axe else None

    async def main():
        found = []
        async with async_playwright() as p:
            try:
                browser = await p.chromium.launch()
            except Exception as e:
                need(False, f"Chromium not available: {e}")
            for theme in ("light", "dark"):
                for lang in ("he", "en"):
                    for page in pages:
                        problems, got = await visit(browser, url, page, lang, theme, axe_js)
                        where = f"{page or 'home'} ({lang}, {theme})"
                        found += [f"{where}: {x}" for x in problems]
                        if not axe and theme == "light":
                            kb = sum(n for u, n in got if "/model/vecs" not in u and "/model/words" not in u) / 1024
                            cap = BUDGET_KB["puzzle" if page.startswith("puzzle") else page]
                            if kb > cap:
                                found.append(f"{where}: {kb:.0f} KB on a first visit, budget {cap} KB")
                            found += [f"{where}: loaded {u.split('/')[-1].split('?')[0]}" for u, _ in got if "-rest.woff2" in u]
            await browser.close()
        return found
    return asyncio.run(main())


def test_pages_work_and_stay_light(site):
    """Real security policy in force: no errors, nothing blocked, within budget."""
    problems = check_all(site, axe=False)
    assert not problems, "\n".join(problems)


def test_pages_are_accessible(site):
    problems = check_all(site, axe=True)
    assert not problems, "\n".join(problems)
