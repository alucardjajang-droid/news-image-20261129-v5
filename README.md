# The World Today — Sunday 29 November 2026

[![The World Today — news-image-20261129](https://make.fun/badge/news-image-20261129.svg)](https://make.fun/bounty/news-image-20261129?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261129)
[![Rank](https://make.fun/badge/news-image-20261129/alucardjajang-droid/news-image-20261129-v5/rank.svg)](https://make.fun/bounty/news-image-20261129/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261129)
[![Reward](https://make.fun/badge/news-image-20261129/alucardjajang-droid/news-image-20261129-v5/reward.svg)](https://make.fun/bounty/news-image-20261129?utm_source=github&utm_medium=readme&utm_campaign=news-image-20261129)

A single-page broadsheet newspaper image summarising world news of
**Sunday 29 November 2026** (UTC day): **51 dated stories, 12 regions,
13 drawn scenes** — 3 hero stories, 10 cards, and 38 more in the ALSO list.

## What is on the page

- **Top story:** DR Congo Ebola deaths pass 6,000 — 6,025 deaths, 12,254 cases.
- **Spain's right wins a majority** — PP 132, Vox 52, 186 with two allies; Sánchez concedes.
- **Zelensky offers a front-line truce** as 162 Russian drones strike overnight.
- KPI strip, 00–24h UTC timeline, world map with 13 numbered pins, region bar,
  and a DATE CHECK box listing the stories left out because they happened on
  another day (LA M5.0 quake was Saturday, WHO measles report was Friday, and more).

## How it is made

`main.py` (Python 3.13, standard library only, no network) draws `entry.png`
(1024×1024, 464,869 bytes) deterministically — run it twice and the outputs are
byte-identical.

```sh
python3 main.py   # writes entry.png
```

The headline change in this version is **typography**. Earlier versions used a
hand-drawn 5×7 bitmap font, so all text looked pixelated and 8-bit. This version
defines its own **Hershey-style stroke/vector font in code** — every glyph
(A–Z, a–z, 0–9, punctuation, accented á é í ó ú ñ) is a set of polylines written
by hand in the program, drawn with Xiaolin Wu anti-aliased lines at 2×
supersampling and downsampled by 2×2 box averaging. Headlines get programmatic
serif ticks at stroke ends; body text stays a clean stroke face that remains
legible down to 7.5 px. No font file is downloaded or embedded — every glyph is
the author's own writing in `main.py`.

All 13 scenes (Ebola clinic, Spanish hemicycle, Kyiv skyline, Hormuz tankers,
Taiwan ballot, Qatar GP, Davis Cup, Swiss vote, Kohlu mine, Sudan, Cygnus XL,
Shenzhou-23, Twickenham) and the world map are drawn with the same vector
primitives. Every story's date was verified by web search before inclusion;
see `DOSSIER.md` for the source and verified date of each of the 51 stories.
