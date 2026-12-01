"""Human-written reference poems, scraped from the web (dated before ChatGPT, so written by people).

- `fetch`: polite, cached fetching, live or through Wayback Machine snapshots
- `parse`: the source manifest (`benchmark/human_sources.yaml`) and HTML → poem candidates
- `clean`: filters (date, template, length, language, genre, rhyme) and near-duplicate removal
- `collection`: build and save `data/private/human_poems.json`, keeping manual decisions across re-scrapes
"""
