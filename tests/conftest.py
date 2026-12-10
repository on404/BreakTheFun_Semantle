import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


@pytest.fixture(scope="session")
def answers():
    with open(os.path.join(ROOT, "site", "data", "answers.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="session")
def model():
    """The solver's word model: downloaded on first use (~72 MB) into the repo folder, or taken from
    BTF_MODEL_DIR. Tests that need it are skipped when it can't be had (no network)."""
    import requests
    import semantle_solver as S
    folder = os.environ.get("BTF_MODEL_DIR", ROOT)
    try:
        words, vecs = S.load_site_model(folder, requests.Session())
    except Exception as e:  # pragma: no cover - only without network
        pytest.skip(f"word model not available: {e}")
    F = S.fingerprints(vecs, os.path.join(folder, f"hebrew_w2v_fp{S.FP_POOL}.npy"))
    return words, vecs, F, S.game_pool_size(folder)
