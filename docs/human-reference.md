# Human reference poems

Real, human-written Sinterklaas poems, scored with the same rules and judges as the models. They answer the question "how do people do?" and serve as a sanity check on the judges.

## Collecting them

`benchmark/human_sources.yaml` lists the sources: pages, a CSS selector for the poems, and how one match splits into poems (`element`, `headings` or `separator`). A regex `pattern` can replace the selector, and `exclude` removes quoted posts or signatures first. It holds no poem text.

```sh
uv run python scripts/dev/scrape_human_poems.py                         # -> data/private/human_poems.json
uv run python scripts/dev/score_poems.py data/private/human_poems.json   # rhyme and length per poem
uv run python scripts/bench/label_human_poems.py                        # roast level, recipient, real poem or not
```

Fetching respects robots.txt and waits between requests to a host. Pages are cached in `results/cache/scrape/`, so a rerun after changing a filter needs no network (`--offline`).

## Human-only by date

A poem counts only if it is dated before **2022-12-01**, the day after ChatGPT launched: by its publication date, or by a Wayback Machine capture before that day. Undated poems are dropped, because there's no way to tell they're human. A Wayback request can redirect to a newer capture, so the capture date is read from the final URL.

## Filters

Checks run cheapest first, and each rejection records its reason:

1. **date** before the cutoff;
2. **template:** no fill-in blanks such as "[naam]";
3. **length:** 6–60 verse lines;
4. **language:** enough common Dutch function words;
5. **genre:** mentions Sinterklaas, Piet, a surprise, a gift or pakjesavond;
6. **rhyme:** the best-fitting common scheme scores at least 0.5;
7. **duplicate:** near-identical to a poem already kept, since poems get copied between sites.

Then an LLM labels every kept poem: is it a real surprise poem, for whom, how hard does it tease. The judges need a teasing level, and a scraped poem has no instruction, so the level is read off the poem. Manual decisions (`"manual": {"keep": false, "note": "..."}`) and labels are stored per poem, and survive a re-scrape. A manual decision overrides everything.

## Private

The poems are copyrighted and may name real people. They stay in the gitignored `data/private/`; only the scraper and the source list are committed. The same goes for any poems of your own (`data/private/own_poems.json`, with per-poem `author` and, for an unusual form, `scheme`).

## Bias

Web poems are a selection: people post the poems they're proud of, and sites post "examples". Judged without an assignment, a human poem is scored on *Persoonlijk* by how specific its details are, which is a different test from following given traits.
