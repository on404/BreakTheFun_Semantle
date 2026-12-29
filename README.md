# BreakTheFun · Semantle

Automated nightly solver, progressive hint system, and interactive word-vector calculator for [Hebrew Semantle (סמנטעל)](https://semantle.ishefi.com/).

**[Live Site](https://on404.github.io/BreakTheFun_Semantle/)** · [Score Calculator](https://on404.github.io/BreakTheFun_Semantle/calc.html) · [Stats](https://on404.github.io/BreakTheFun_Semantle/stats.html) · [Semantle & AI](https://on404.github.io/BreakTheFun_Semantle/llm.html) · [RSS Feed](https://on404.github.io/BreakTheFun_Semantle/feed.xml)

---

Every night, a scheduled job cracks the daily Hebrew Semantle puzzle and publishes the result—**spoiler-free until you click**. Whether you want a gentle nudge via progressive hints, a trace of how the solver converged on the answer, or a sandbox to explore Hebrew word vectors, everything is hosted statically on GitHub Pages.

## Features

### Daily Puzzle & Hints
- **Spoiler-free reveal:** Today's secret word stays blurred until you click to uncover it.
- **Progressive hints:** Ordered from vague to specific—written meaning clues (part of speech, short description, dictionary definition, and a Wikipedia excerpt with the target word blanked out and source links attached), followed by letter count and the first letter.
- **Solver trace (*How it got there*):** Every guess the solver made, alongside the game's exact score and rank.
- **Archive & run status:** Browse past puzzles (marked `✓` once the game officially confirms them as yesterday's word) and check the last-run status line (cracked, waiting for a new puzzle, or failed). Each solved day also has its own page (`puzzle-N.html`) with its hints and a hidden answer.

### Score Calculator & Vector Sandbox
- **Live scoring & word arithmetic:** Enter any word or vector expression (such as `מלך - גבר + אישה`) to check its score and rank against today's—or any past day's—hidden target.
- **Step-by-step math walkthrough:** Inspect the raw 100-dimensional vectors, element-wise multiplication, dot product, length normalization (cosine similarity), `×100` scaling, an exact geometric drawing of the angle between vectors, and how similarity maps to rank.
- **3D neighborhood & table view:** Rotate an interactive 3D plot of the nearest words around the hidden target, or inspect the same neighborhood as a table. Input words are excluded from the neighbor list by default (matching classic word2vec demos), with a single toggle to reveal them and see how often one of your input words is actually the closest vector.
- **Custom semantic axes:** Choose two pairs of opposite words (e.g., `man ↔ woman`, `child ↔ old`) to project and plot every word by how strongly it leans toward each pole.
- **Pairwise comparison:** Compare any two words directly.
- **Mini-games:** Play **Which is closer?** and **Odd one out** across four difficulty levels (*Easy*, *Medium*, *Hard*, *Impossible*). Games start on *Easy* and advance after three consecutive right answers (or you can lock a chosen level); real similarity scores appear after every answer.

### Browser Extension, Stats & Extras
- **Cross-browser extension:** Available for Chrome, Edge, Brave, Opera, Firefox, and Safari (downloads on the calculator page). Opens the calculator in a toolbar popup with live score/rank against today's hidden word, nearest neighbors, word sums, per-puzzle guess history, and a right-click context menu to score any highlighted word on the web.
- **Stats:** Track daily guess counts and measure how far the game's scores diverge from our public word model.
- **Semantle & AI:** A page that shows, with live demos on the real word vectors, how the idea behind this site is the first step inside LLMs such as ChatGPT, and what they add to it.
- **Localization, PWA & feeds:** Full Hebrew (default, RTL) and English (LTR) UI, light/dark themes, responsive layout, offline PWA installation, an RSS feed, and a [Telegram channel](https://t.me/BreakTheFun_Semantle) with each new word. The [privacy page](https://on404.github.io/BreakTheFun_Semantle/privacy.html) explains what the site and extension store (nothing leaves your browser).

## How the Solver Works

1. **Model baseline:** Both the game and this solver score guesses via `cosine similarity × 100` using 100-dimensional word2vec models trained with the public [hebrew-w2v](https://github.com/Iddoyadlin/hebrew-w2v) recipe (Hebrew Wikipedia with split prefixes). Because the two builds differ slightly, real game scores typically vary from our local model by ~2.4 points.
2. **Pre-guess pruning:** Before sending a single guess, the solver reads the three public benchmark scores on the game's home page (the closest, 10th-closest, and 1000th-closest words to the secret) and compares them against every common word's neighborhood, immediately eliminating most of the vocabulary.
3. **Information-theoretic search:** After each guess, the solver scores every remaining candidate by how well it explains all observed scores (allowing for model variance) and selects the next guess to split the remaining candidates as evenly as possible. If game scores diverge further from the local model than expected, it automatically switches to a slower pattern-matching fallback that compares relative score curves.
4. **Rate-limit etiquette:** Most puzzles are solved in **2–6 guesses**, sent in bursts strictly within the game's rate limits—never faster. Each run checks the active puzzle number first and exits immediately if the puzzle is already solved.

## Automation & Schedule

- **Nightly solver (`.github/workflows/daily.yml`):** Started at `00:03` UTC, just after the game switches words, by an outside timer (cron-job.org); GitHub's own schedule checks every 10 minutes until `02:51` UTC as a fallback. It solves the puzzle, generates written hints, validates `site/data/answers.json`, and deploys to GitHub Pages.
- **Defensive behavior:** Each run identifies itself, respects server backoff delays when the game is busy, and aborts immediately if the game's responses stop matching expected formats—ensuring upstream changes fail loudly rather than publishing a wrong answer.
- **Change detection (`.github/workflows/watch.yml`):** Runs weekly to diff the game's HTML and scripts against the last known snapshot and alerts if anything changed.

## Project Structure

| Path | Description |
| --- | --- |
| `semantle_solver.py` | Core solver (`--record` saves the day's result for the website) |
| `game_api.py`, `word_model.py`, `archive.py` | The solver's parts: talking to the game, loading the word model, and the website's archive |
| `build_site.py` | Generates the static site, RSS feed, sitemap, status page, and the calculator's 50,000-word model (~6 MB) |
| `hints.py` | Fetches and sanitizes written meaning hints from Hebrew Wiktionary and Wikipedia |
| `check_data.py` | Validates `answers.json` integrity before saving |
| `import_guesses.py` | Adds days the nightly run missed from your local solver logs (`python import_guesses.py semantle_guesses_*.json`) |
| `watch_game.py` | Detects structural changes in the game's page and scripts |
| `notify.py` | Optional Telegram notification sender |
| `share_cards.py` | Draws the picture shown when a puzzle link is shared |
| `extension/`, `build_extension.py` | Browser extension source and packaging script for each browser |
| `site/` | Frontend files: `index.html`, `calc.html` with `calc.js` and `calc.css`, `explain.js`, `stats.html`, `llm.html` with `llm.js` and `llm.css`, and `i18n.js` (Hebrew/English strings, split per language when built) |
| `.github/workflows/daily.yml` | Nightly solve-and-deploy workflow |
| `.github/workflows/watch.yml` | Weekly upstream game monitor |
| `.github/workflows/checks.yml` | Tests on every push and pull request |
| `.github/workflows/extension.yml` | Packs the browser extension and attaches it to a GitHub Release |
| `tests/` | Offline replays of archived days, hint masking, texts, data, extension and game-watcher checks, plus the built site in a real browser: accessibility, errors and page weight (`python -m pytest`) |
| `requirements.txt`, `requirements-dev.txt` | Pinned versions |

## Run the Solver Locally

```bash
pip install -r requirements.txt
python semantle_solver.py
```

The first run downloads the word model (~72 MB) and precomputes nearest-neighbor metrics for common words (a few minutes); subsequent runs start in seconds.

## Credits & Disclaimer

- **Hebrew Semantle:** Created by [ishefi](https://github.com/ishefi/semantle-he).
- **Word model recipe:** [hebrew-w2v](https://github.com/Iddoyadlin/hebrew-w2v) by Iddo Yadlin (Apache-2.0).
- **Fonts:** Rubik and IBM Plex Mono (SIL Open Font License).

*This project is unofficial and not affiliated with Hebrew Semantle.*

## License

[GPL-3.0](LICENSE)
