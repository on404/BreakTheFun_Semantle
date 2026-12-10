# BreakTheFun · Semantle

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
