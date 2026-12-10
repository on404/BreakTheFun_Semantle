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

- **Today's word**, blurred until you click. **Hints** first: words at rising ranks in the game's
  own top-1000 list (each one checked against the game), then the number of letters, then the
  first letter.
- **How it got there**: every guess the solver made, with the game's score and rank.
- **Archive** of past days. Each answer is marked ✓ once the game itself names it as
  "yesterday's word".
- **Score calculator**: type a word, or a sum like `מלך - גבר + אישה`, and see:
  - its score and rank against the day's word (or any past day's), the way the game would give it;
  - a step-by-step walkthrough with the real numbers: the two 100-number vectors, multiplying
    them number by number, the dot product, dividing by the lengths (the cosine), ×100, an exact
    drawing of the angle between the vectors, and how the score becomes a rank;
  - the nearest words and a 3D view you can rotate, with the day's word as a hidden target;
  - a comparison of any two words or word sums.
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
puzzle, saves the result to `site/data/answers.json`, adds hint words, and publishes the site to
GitHub Pages.

## Files

| File | What it does |
|---|---|
| `semantle_solver.py` | The solver; `--record` saves the day's result for the website |
| `build_site.py` | Builds the site: RSS, sitemap, status, and the calculator's word model (50,000 common words, about 6 MB) |
| `notify.py` | Optional Telegram post |
| `site/` | The website: `index.html`, `calc.html` (+ `explain.js`), `stats.html`, `i18n.js` (all texts in Hebrew and English) |
| `.github/workflows/daily.yml` | The nightly run |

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
