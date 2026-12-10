# BreakTheFun · Semantle

**🔓 Live site: https://on404.github.io/BreakTheFun_Semantle/**
· [Vector calculator](https://on404.github.io/BreakTheFun_Semantle/calc.html)
· [Stats](https://on404.github.io/BreakTheFun_Semantle/stats.html)
· [RSS feed](https://on404.github.io/BreakTheFun_Semantle/feed.xml)

Cracks the daily word of [Hebrew Semantle](https://semantle.ishefi.com/) automatically and
publishes it on a small website (GitHub Pages), every night at 00:01 Israel time.

The site's code switches to a new word at 00:00 UTC (02:00/03:00 in Israel), so the job also runs
at 00:01 UTC. Each run reads the puzzle number on the game's home page first and exits straight
away if that puzzle is already solved, so the extra runs cost nothing.

## How it works

- `semantle_solver.py` plays the game through its public API, the same requests the web page
  makes. The game's model is a word2vec model trained with the public
  [hebrew-w2v](https://github.com/Iddoyadlin/hebrew-w2v) recipe; the solver downloads a public
  model built from that recipe (~72 MB). Against real game scores it is within about
  2.5 points.
- Before guessing, it compares the three numbers on the game's home page (the scores of the
  secret's closest, 10th and 1000th closest words) against every common word. Then each
  guess is picked to tell the remaining candidates apart. It usually needs 5–8 guesses.
- It sends guesses in bursts, exactly as fast as the game's rate limit allows
  (10 requests per 20 s per IP), never faster.
- `.github/workflows/daily.yml` runs it on a schedule, saves the result in
  `site/data/answers.json`, and publishes the site (`build_site.py` adds the latest puzzle
  number and a `sitemap.xml`) to GitHub Pages.

## The website

- **Today's word**, hidden until you click, with **step-by-step hints**: words at rising
  ranks in the game's own top-1000 list (checked against the game, not guessed), then the
  number of letters, then the first letter. Hint progress is remembered per browser.
- **Share** button (spoiler-free text), **archive** of past days, each marked
  "✓ confirmed" once the game's home page names it as yesterday's word.
- **How the score works** (`calc.html`): type a word or a word sum and see, step by step with the
  real numbers, how the game scores it against the day's word: the 100-number vectors as colour
  strips (hover to read them), the number-by-number products, the dot product, dividing by the
  lengths (cosine), ×100, an exact drawing of the angle between the two vectors, and how the score
  turns into a rank. Compare two words gets the same walkthrough.
- **Vector calculator** (same page): add and subtract words (`מלך - גבר + אישה`), see the
  nearest words with game-style scores and a rotatable 3D view of the vectors, or compare two
  words. Runs in the browser on the 50,000 most common words of the same model (compressed to
  8 bits per number, about 6 MB, built by `build_site.py`). Everything you type is also scored
  against the day's word (or any past day's): score, game-style rank (999 = closest) or "cold",
  a table of your tries, and the word as a hidden ◆ target in the 3D view. Words the game itself
  scored that day (the solver's guesses and hint words) show the game's exact numbers.
- **Stats** page (`stats.html`): guesses per day and how far the game's scores are from our
  model; a sudden jump there would mean the game changed its model.
- **Last run** line: whether the latest run cracked the word, found no new word yet, or failed.
- **Hebrew / English** switch on every page (Hebrew by default, right-to-left; texts in `site/i18n.js`).
- **RSS** feed (`feed.xml`), light/dark theme, works offline and can be installed as an app
  ("Add to Home Screen"). Fonts are served from the site itself.

### Telegram (optional)

To post each new word to a Telegram channel (as a tap-to-reveal spoiler):
1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Add the bot to your channel as an admin.
3. In **Settings → Secrets and variables → Actions**, add `TELEGRAM_BOT_TOKEN` (the token) and
   `TELEGRAM_CHAT_ID` (e.g. `@your_channel`).

## Setup (once)

1. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
2. **Settings → Actions → General → Workflow permissions: Read and write permissions.**
3. To run it right away instead of waiting for midnight:
   **Actions → Crack today's word → Run workflow**.

The site is then at `https://on404.github.io/BreakTheFun_Semantle/`.

### Getting it on Google

1. Open [Google Search Console](https://search.google.com/search-console), add a
   **URL prefix** property: `https://on404.github.io/BreakTheFun_Semantle/`.
2. Verify with the **HTML file** method: put the `google….html` file Google gives you into
   `site/`, commit, and wait for the next run (or run the workflow by hand).
3. In **Sitemaps**, submit `sitemap.xml`. Then **URL inspection → Request indexing**.

## Run it yourself

```
pip install numpy requests truststore
python semantle_solver.py
```

Options: `--record FILE` saves the result as JSON (used by the workflow), `--delay 3` uses a
fixed pace, `--fasttext` / `--vectors FILE` use another word model.

## Credits

Hebrew Semantle is by ishefi ([source](https://github.com/ishefi/semantle-he)). The word model
recipe is hebrew-w2v by Iddo Yadlin (Apache-2.0). This project is unofficial.
