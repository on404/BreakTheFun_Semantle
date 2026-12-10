# BreakTheFun · Semantle

**🔓 https://on404.github.io/BreakTheFun_Semantle/**
· [Score calculator](https://on404.github.io/BreakTheFun_Semantle/calc.html)
· [Stats](https://on404.github.io/BreakTheFun_Semantle/stats.html)
· [RSS](https://on404.github.io/BreakTheFun_Semantle/feed.xml)

Every night this project cracks the secret word of [Hebrew Semantle (סמנטעל)](https://semantle.ishefi.com/)
automatically and publishes it on a small website: spoiler-free until you click, with step-by-step
hints for anyone who'd rather keep playing, and a calculator that shows exactly how the game turns
a guess into a score.

## The website

- **Today's word**, blurred until you click. **Hints** first, from vague to specific: written
  clues about the word's meaning (part of speech, a short description, a dictionary definition,
  a line from Wikipedia, each with the word itself blanked out and a link to its source), then
  the number of letters, then the first letter.
- **How it got there**: every guess the solver made, with the game's score and rank.
- **Archive** of past days. Each answer is marked ✓ once the game itself names it as
  "yesterday's word".
- **Score calculator**: type a word, or a sum like `מלך - גבר + אישה`, and see:
  - its score and rank against the day's word (or any past day's), the way the game would give it;
  - a step-by-step walkthrough with the real numbers: the two 100-number vectors, multiplying
    them number by number, the dot product, dividing by the lengths (the cosine), ×100, an exact
    drawing of the angle between the vectors, and how the score becomes a rank;
  - the nearest words and a 3D view you can rotate, with the day's word as a hidden target, plus
    the same picture as a table. The words you typed are hidden from the list, as in the famous
    examples; one tick shows them too, and how often one of them is really the closest;
  - **your own axes**: pick two pairs of opposite words (man ↔ woman, child ↔ old) and see every
    word placed by how much it leans to each end;
  - a comparison of any two words or word sums;
  - two small games: **which is closer?** and **odd one out**, with the real scores shown after
    each answer, at four levels (easy, medium, hard, impossible). They start easy and move up after three
    right answers in a row; picking a level keeps it.
- **Browser extension** for Chrome, Edge, Brave, Opera, Firefox and Safari: the calculator in a
  toolbar popup, with the score and rank against today's word (still hidden), the nearest words,
  word sums, and your tries kept per puzzle. Select a word on any site and right-click to calculate
  it. Downloads are on the calculator page.
- **Stats**: guesses needed per day, and how far the game's scores are from our model.
- **Last run** line: whether last night's run cracked the word, is waiting for a new one, or failed.
- Hebrew (default, right-to-left) or English, light or dark theme, works on any screen size,
  works offline and installs as an app. **RSS** feed and an optional Telegram post for each new word.

## How the solver works

- The game scores a guess as the cosine similarity ×100 between word2vec vectors. Its model was
  trained with the public [hebrew-w2v](https://github.com/Iddoyadlin/hebrew-w2v) recipe (Hebrew
  Wikipedia, prefixes split off), and the solver uses a public model built from the same recipe.
  On real game scores the two differ by about 2.5 points.
- Before the first guess it compares the three numbers on the game's home page (the scores of the
  secret's closest, 10th closest and 1000th closest words) with those of every common word, which
  rules out most of the vocabulary.
- After each guess it scores every word by how well it explains all the scores so far, allowing
  for the model difference, and picks the next guess to split the remaining candidates best.
  If the scores turn out much further from its model than expected, it switches to a slower
  method that only compares the pattern of the scores.
- It usually needs **5–8 guesses**. It sends them in bursts exactly as fast as the game's rate
  limit allows, never faster.
- Each day is identified by the game's puzzle number, so a run that finds an already-solved
  puzzle just stops.

## Schedule

A GitHub Actions workflow (`.github/workflows/daily.yml`) runs at 00:01 Israel time, again at
00:01 UTC (when the game's code switches words), and twice more as a backup. It solves the
puzzle, adds written hints, checks the data, saves it to `site/data/answers.json`, and publishes
the site to GitHub Pages. Each nightly run is careful with the game: it names itself, waits as long
as the game asks when it is busy, and stops at once if the game's replies stop looking as expected,
so a change on the game's side ends in a clear failure rather than a wrong answer. A weekly check
(`.github/workflows/watch.yml`) also compares the game's page and scripts with the last known
version and fails if they changed.

## Files

| File | What it does |
|---|---|
| `semantle_solver.py` | The solver; `--record` saves the day's result for the website |
| `build_site.py` | Builds the site: RSS, sitemap, status, and the calculator's word model (50,000 common words, about 6 MB) |
| `extension/`, `build_extension.py` | The browser extension, and the script that packs it for each browser |
| `hints.py` | Written meaning hints from Hebrew Wiktionary and Wikipedia |
| `check_data.py` | Checks `answers.json` before it is saved |
| `watch_game.py` | Notices changes in the game's page and scripts |
| `notify.py` | Optional Telegram post |
| `site/` | The website: `index.html`, `calc.html` (+ `explain.js`), `stats.html`, `i18n.js` (all texts in Hebrew and English) |
| `.github/workflows/daily.yml` | The nightly run |
| `.github/workflows/watch.yml` | The weekly check of the game |

## Run the solver yourself

```
pip install numpy requests truststore
python semantle_solver.py
```

The first run downloads the word model (about 72 MB) and measures each common word's closest
words (about a minute); after that it starts in seconds.

## Credits

Hebrew Semantle is by ishefi ([source](https://github.com/ishefi/semantle-he)). The word model
recipe is hebrew-w2v by Iddo Yadlin (Apache-2.0). Fonts: Frank Ruhl Libre, IBM Plex Mono and
Inter (SIL Open Font License). This project is unofficial and not affiliated with the game.
