"""The word model: downloading it, loading it, and the per-word fingerprints the solver uses.
Part of semantle_solver.py, split out so each piece can be read and tested on its own."""
from __future__ import annotations

import os
import re
import sys
import time
from typing import Optional

import numpy as np

HEB_WORD = re.compile(r"^[א-ת]{2,24}$")


# --------------------------------------------------------------------------- #
# Embedding model
# --------------------------------------------------------------------------- #
def _iter_vectors(path: str, limit: int):
    """Read word2vec/fastText files (.vec text, .vec.gz, or word2vec .bin) with numpy only."""
    import gzip

    opener = gzip.open if path.endswith(".gz") else open
    if path.endswith(".bin"):
        with opener(path, "rb") as f:
            n, dim = map(int, f.readline().split())
            for _ in range(min(n, limit)):
                buf = bytearray()
                while (ch := f.read(1)) not in (b" ", b""):
                    if ch != b"\n":
                        buf += ch
                vec = np.frombuffer(f.read(4 * dim), dtype=np.float32)
                yield buf.decode("utf-8", "ignore"), vec
        return
    with opener(path, "rt", encoding="utf-8", errors="ignore") as f:
        header = f.readline().split()
        dim = int(header[1]) if len(header) == 2 else len(header) - 1
        if len(header) != 2:  # file has no "count dim" header line
            yield header[0], np.asarray(header[1:], dtype=np.float32)
        for i, line in enumerate(f):
            if i >= limit:
                break
            parts = line.rstrip().rsplit(" ", dim)
            if len(parts) != dim + 1:
                continue
            try:
                yield parts[0], np.asarray(parts[1:], dtype=np.float32)
            except ValueError:
                continue


# The public twin of the game's own model: Iddo Yadlin's hebrew-w2v (word2vec,
# skip-gram, 100 dims, Hebrew Wikipedia with prefixes split off; Apache-2.0).
# The site says its model "was trained as described" there. Checked against 18
# real site scores it is off by ~2.5 points (r = 0.99). Copy pinned to a commit
# of github.com/eyalkaufman/semantle-kakianaki, verified by SHA-256.
_SITE_BASE = ("https://raw.githubusercontent.com/eyalkaufman/semantle-kakianaki/"
              "67855af548eea367abc1866f5cad4f61c61709d5/backend/data/")
SITE_MODEL = {
    "hebrew_w2v_words.txt": (_SITE_BASE + "words_full.txt",
                             "ce387872ec6a6cebffee13c3abe317cdc79f6bfb5e0c6ad2e643cb9c1a9af643"),
    "hebrew_w2v_vectors.npy": (_SITE_BASE + "vectors_full.npy",
                               "eb315e22d710cba44c84960abea4f53347d117aa73c08af639c2687c15db0d23"),
}
FASTTEXT_URL = "https://dl.fbaipublicfiles.com/fasttext/vectors-wiki/wiki.he.vec"


def download_file(url: str, path: str, session, sha256: Optional[str] = None) -> None:
    """Download url to path with a progress display, resuming a partial download."""
    import hashlib

    part = path + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    headers = {"Range": f"bytes={have}-"} if have else {}
    print(f"Downloading {os.path.basename(path)} (one time only)")
    done = have
    with session.get(url, headers=headers, stream=True, timeout=60) as r:
        if r.status_code != 416:  # 416 = the partial file is already complete
            r.raise_for_status()
            if have and r.status_code != 206:  # server ignored the resume request
                have = done = 0
            total = have + int(r.headers.get("Content-Length", 0))
            last = 0.0
            with open(part, "ab" if have else "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
                    done += len(chunk)
                    if time.time() - last > 0.5:
                        last = time.time()
                        pct = f"{100 * done / total:5.1f}%" if total else ""
                        print(f"\r  {done / 2**20:7.1f} MB {pct}", end="", flush=True)
    print(f"\r  {done / 2**20:7.1f} MB  done")
    if sha256:
        h = hashlib.sha256()
        with open(part, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        if h.hexdigest() != sha256:
            os.remove(part)
            sys.exit(f"Download of {path} was corrupted (checksum mismatch). Run again to retry.")
    os.replace(part, path)


def load_site_model(folder: str, session) -> tuple[list[str], np.ndarray]:
    for name, (url, sha) in SITE_MODEL.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            download_file(url, path, session, sha)
    raw = open(os.path.join(folder, "hebrew_w2v_words.txt"), encoding="utf-8").read().split("\n")
    vecs = np.load(os.path.join(folder, "hebrew_w2v_vectors.npy"))
    keep = [i for i, w in enumerate(raw[:len(vecs)]) if HEB_WORD.match(w)]
    words = [raw[i] for i in keep]
    vecs = vecs[keep].astype(np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
    return words, vecs


FP_POOL = 30000  # words that get a fingerprint (secrets are almost always among them)
GAME_POOL = 10001  # the game picks its secret from its model's first 10,001 words


def game_pool_size(folder: str) -> int:
    """How many of our (Hebrew-only) words fall inside the game's secret pool: the pool is the first
    GAME_POOL entries of the model's own list, which also holds a few non-Hebrew tokens we drop."""
    raw = open(os.path.join(folder, "hebrew_w2v_words.txt"), encoding="utf-8").read().split("\n")
    return sum(1 for w in raw[:GAME_POOL] if HEB_WORD.match(w))


def fingerprints(vecs: np.ndarray, cache: str, n_pool: int = FP_POOL) -> np.ndarray:
    """
    For each of the n_pool most common words: the scores of its 1st, 11th and
    999th closest words. These are the three numbers the site shows on its home
    page for today's secret ("closest", "10th closest", "1000th closest"; the
    site's code takes the 11th and 999th, so we do too). Computed once (about a
    minute) and saved.
    """
    n_pool = min(n_pool, len(vecs))
    if os.path.exists(cache):
        F = np.load(cache)
        if F.shape == (n_pool, 3):
            return F
    print("One-time setup: measuring each common word's closest words (about a minute)")
    out = np.empty((n_pool, 3), np.float32)
    VT = np.ascontiguousarray(vecs.T)
    for a in range(0, n_pool, 256):
        b = min(a + 256, n_pool)
        S = vecs[a:b] @ VT
        S[np.arange(b - a), np.arange(a, b)] = -9.0  # a word is not its own neighbour
        part = np.partition(S, [-999, -11, -1], axis=1)
        out[a:b] = 100.0 * part[:, [-1, -11, -999]]
        print(f"\r  {100 * b / n_pool:5.1f}%", end="", flush=True)
    print("\r  done   ")
    np.save(cache, out)
    return out


def load_vectors(path: str, limit: int) -> tuple[list[str], np.ndarray]:
    cache = f"{path}.{limit}.heb.npz"
    if os.path.exists(cache):
        z = np.load(cache, allow_pickle=False)
        return [str(w) for w in z["words"]], z["vecs"]

    print(f"Loading {path} (first {limit:,} words) ... this takes a minute the first time")
    words, rows, seen = [], [], set()
    for w, v in _iter_vectors(path, limit):  # files are ordered by frequency
        if HEB_WORD.match(w) and w not in seen:
            seen.add(w)
            words.append(w)
            rows.append(v)
    if not words:
        sys.exit(f"No Hebrew words found in {path} - is it a Hebrew word2vec/fastText file?")
    vecs = np.asarray(rows, dtype=np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
    np.savez(cache, words=np.array(words), vecs=vecs)
    print(f"Kept {len(words):,} Hebrew words (cached to {cache})")
    return words, vecs
