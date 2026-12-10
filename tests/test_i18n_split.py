"""The built site ships one texts file per language; each must hold every key the page can ask for."""
import json, os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import build_site  # noqa: E402


def load(path):
    src = open(path, encoding="utf-8").read()
    m = re.fullmatch(r'window\.I18N = \{(he|en): (.*)\};\n', src, re.S)
    assert m, path
    return m.group(1), json.loads(m.group(2))


def test_split_files_cover_every_key(tmp_path):
    shutil.copy(os.path.join(ROOT, "site", "i18n.js"), tmp_path / "i18n.js")
    build_site.split_i18n(str(tmp_path))
    assert not (tmp_path / "i18n.js").exists()
    he_src, en_src = build_site.texts(str(ROOT + "/site"), "he"), build_site.texts(str(ROOT + "/site"), "en")
    lang, he = load(tmp_path / "i18n.he.js")
    assert lang == "he" and set(he) == set(he_src) | set(en_src)
    assert all(he[k] == v for k, v in he_src.items())            # Hebrew where there is Hebrew...
    assert all(he[k] == en_src[k] for k in set(en_src) - set(he_src))   # ...English where there is not
    lang, en = load(tmp_path / "i18n.en.js")
    assert lang == "en" and en == en_src
