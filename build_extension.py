"""Pack the browser extension, one copy per browser family, from a built site.

    python build_extension.py <built-site-dir> <out-dir>

The extension carries the site's word model (model/words.txt, model/vecs.bin), its texts
(i18n.js) and fonts; each day's word comes from the site when the popup opens.
Out: breakthefun-chromium.zip (Chrome, Edge, Brave, Opera), breakthefun-firefox.zip,
breakthefun-safari.zip (a folder for Apple's safari-web-extension-converter)."""
import json
import re
import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "extension")
FONTS = ([f"rubik-hebrew-{w}-normal.woff2" for w in (400, 700, 800)]
         + [f"rubik-latin-{w}-normal-{p}.woff2" for w in (400, 700, 800) for p in ("core", "rest")])


def manifest_for(browser: str) -> dict:
    m = json.load(open(os.path.join(SRC, "manifest.json"), encoding="utf-8"))
    if browser == "firefox":
        m["background"] = {"scripts": ["background.js"]}
        m["browser_specific_settings"] = {"gecko": {
            "id": "breakthefun-semantle@on404.github.io", "strict_min_version": "142.0",
            "data_collection_permissions": {"required": ["none"]}}}
    elif browser == "safari":
        m["background"] = {"scripts": ["background.js"], "persistent": False}
    return m


def stage(site: str, dest: str, browser: str) -> None:
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(SRC, dest, ignore=shutil.ignore_patterns("manifest.json", "README*", ".*"))
    os.makedirs(os.path.join(dest, "model"), exist_ok=True)
    for f in ("words.txt", "vecs.bin"):
        shutil.copyfile(os.path.join(site, "model", f), os.path.join(dest, "model", f))
    # both languages: the popup switches language in place. The built site keeps one file per
    # language, so take the full file from the source folder when the built one is gone
    texts = os.path.join(site, "i18n.js")
    if not os.path.exists(texts):
        texts = os.path.join(HERE, "site", "i18n.js")
    shutil.copyfile(texts, os.path.join(dest, "i18n.js"))
    os.makedirs(os.path.join(dest, "fonts"), exist_ok=True)
    css = []
    for block in open(os.path.join(site, "fonts", "fonts.css"), encoding="utf-8").read().split("@font-face")[1:]:
        if any(f in block for f in FONTS):
            css.append("@font-face" + block.strip())
    for f in FONTS:
        shutil.copyfile(os.path.join(site, "fonts", f), os.path.join(dest, "fonts", f))
    shutil.copyfile(os.path.join(site, "fonts", "LICENSE-Rubik.txt"), os.path.join(dest, "fonts", "LICENSE-Rubik.txt"))
    open(os.path.join(dest, "fonts", "fonts.css"), "w", encoding="utf-8").write("\n".join(css) + "\n")
    json.dump(manifest_for(browser), open(os.path.join(dest, "manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


def zip_dir(folder: str, out: str, top: str = "") -> None:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for root, _, files in os.walk(folder):
            for f in sorted(files):
                p = os.path.join(root, f)
                z.write(p, os.path.join(top, os.path.relpath(p, folder)))


def check() -> str:
    """Stop the build if the packs would disagree: one version for every browser, the same texts in both
    languages, and every file the manifest names present. Returns the version."""
    problems = []
    versions = {b: manifest_for(b).get("version") for b in ("chromium", "firefox", "safari")}
    if len(set(versions.values())) != 1:
        problems.append(f"versions differ: {versions}")
    v = versions["chromium"] or ""
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        problems.append(f"version {v!r} is not like 1.2.3")
    loc = {l: json.load(open(os.path.join(SRC, "_locales", l, "messages.json"), encoding="utf-8")) for l in ("he", "en")}
    if set(loc["he"]) != set(loc["en"]):
        problems.append(f"locale keys differ: {sorted(set(loc['he']) ^ set(loc['en']))}")
    m = manifest_for("chromium")
    for f in [m["action"]["default_popup"], "background.js", *m["icons"].values()]:
        if not os.path.exists(os.path.join(SRC, f)):
            problems.append(f"missing file: {f}")
    if problems:
        sys.exit("Extension check failed:\n  " + "\n  ".join(problems))
    return v


def main() -> None:
    site, out = sys.argv[1], sys.argv[2]
    if not os.path.exists(os.path.join(site, "model", "vecs.bin")):
        sys.exit("No word model in the built site; build the site first.")
    version = check()
    os.makedirs(out, exist_ok=True)
    work = os.path.join(out, ".work")
    for browser in ("chromium", "firefox", "safari"):
        d = os.path.join(work, browser)
        stage(site, d, browser)
        name = os.path.join(out, f"breakthefun-{browser}.zip")
        zip_dir(d, name, "BreakTheFun-Safari" if browser == "safari" else "")
        print(f"{name}: {os.path.getsize(name) / 1e6:.1f} MB")
    shutil.rmtree(work)
    json.dump({"version": version, "files": [f"breakthefun-{b}.zip" for b in ("chromium", "firefox", "safari")]},
              open(os.path.join(out, "version.json"), "w"), indent=1)
    print(f"Extension {version}")


if __name__ == "__main__":
    main()
