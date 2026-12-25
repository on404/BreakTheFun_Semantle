"""The three browser packs are made from one manifest and stay consistent."""
import json
import os
import re

import build_extension as B
from conftest import ROOT

EXT = os.path.join(ROOT, "extension")


def test_one_version_for_every_browser():
    versions = {b: B.manifest_for(b)["version"] for b in ("chromium", "firefox", "safari")}
    assert len(set(versions.values())) == 1, versions
    assert re.fullmatch(r"\d+\.\d+\.\d+", versions["chromium"])


def test_browser_specific_parts():
    assert B.manifest_for("chromium")["background"] == {"service_worker": "background.js"}
    ff = B.manifest_for("firefox")
    assert ff["background"] == {"scripts": ["background.js"]}
    assert ff["browser_specific_settings"]["gecko"]["id"].endswith("@on404.github.io")
    assert B.manifest_for("safari")["background"]["persistent"] is False


def test_locales_match_and_cover_the_manifest():
    he = json.load(open(os.path.join(EXT, "_locales", "he", "messages.json"), encoding="utf-8"))
    en = json.load(open(os.path.join(EXT, "_locales", "en", "messages.json"), encoding="utf-8"))
    assert set(he) == set(en)
    used = set(re.findall(r"__MSG_(\w+)__", open(os.path.join(EXT, "manifest.json"), encoding="utf-8").read()))
    used |= set(re.findall(r'getMessage\("(\w+)"\)', open(os.path.join(EXT, "background.js"), encoding="utf-8").read()))
    assert used <= set(he)
    assert "%s" in he["menuTitle"]["message"] and "%s" in en["menuTitle"]["message"]


def test_files_the_manifest_names_exist():
    m = B.manifest_for("chromium")
    names = [m["action"]["default_popup"], m["background"]["service_worker"], *m["icons"].values()]
    for n in names:
        assert os.path.exists(os.path.join(EXT, n)), n


def test_only_the_needed_permissions():
    m = B.manifest_for("chromium")
    assert set(m["permissions"]) == {"contextMenus", "storage"}
    assert m["host_permissions"] == ["https://on404.github.io/BreakTheFun_Semantle/*"]


def test_every_workflow_restores_the_same_saved_model():
    """GitHub only finds a saved copy when the file list matches the one it was saved with."""
    import yaml
    seen = {}
    for name in ("daily", "checks", "extension"):
        wf = yaml.safe_load(open(os.path.join(ROOT, ".github", "workflows", f"{name}.yml"), encoding="utf-8"))
        for job in wf["jobs"].values():
            for step in job["steps"]:
                w = step.get("with") or {}
                if str(w.get("key", "")).startswith("hebrew-w2v"):
                    seen.setdefault(w["key"], set()).add(w["path"].strip())
    assert len(seen) == 2 and all(len(paths) == 1 for paths in seen.values()), seen


def test_the_popup_opens_on_one_word():
    js = open(os.path.join(EXT, "popup.js"), encoding="utf-8").read()
    assert '$("expr").value = text || "מלך";' in js
