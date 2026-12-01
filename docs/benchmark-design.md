# SintBench benchmark design

Status: draft plan, nothing implemented yet. This document describes what we measure and why; the README describes how to use the repo.

SintBench is a small, fun benchmark for a blog post, not a research paper. Where rigor and effort pull in different directions, we pick the simpler option and say so in the post.

## 1. Goal

Compare LLMs on writing short Dutch Sinterklaas poems ("surprisegedichten"): the rhyming, lightly roasting poems that go with a gift on 5 December. A good Sinterklaas poem:

- rhymes, in a clear and simple scheme (usually couplets, AABB);
- is written in the voice of the Sint or a Piet and addresses the recipient directly;
- uses personal details and anecdotes about the recipient;
- teases: it points out habits and small failings, sharp enough to sting a little, never cruel;
- tells a small story that ends at the gift.

The benchmark scores the checkable parts (form, rhyme, constraints) with rule-based metrics, and the subjective parts (humor, creativity, storyline) with LLM judges.

## 2. Related work

- **POEMetric** ([arXiv:2604.03695](https://arxiv.org/abs/2604.03695), April 2026, ICLR 2026). Our main methodological reference. 203 prompts in 7 English fixed forms, 30 LLMs. Ten metrics: rule-based form accuracy (CMUdict for stress and rhyme), lexical diversity (MATTR), and 1–5 Likert judgments by both an LLM judge (Gemini 2.5 Pro) and 7 human experts. Relevant findings: LLMs score high on form and theme but well below humans on creativity, idiosyncrasy and overall quality; judge–human agreement was moderate (Spearman 0.38, weighted kappa 0.36), so we use a judge panel and check it against human ratings.
- **CCiV** ([arXiv:2602.14081](https://arxiv.org/abs/2602.14081), Feb 2026). Chinese Ci poetry, 17 LLMs. Formal correctness and artistic quality correlate only weakly, which supports reporting form and quality as separate scores.

## 3. Challenge set

About 50 challenges, one YAML record each. Every challenge is a fictional recipient with enough detail to personalize a poem.

### Fields

| Field | Example | Used by |
| --- | --- | --- |
| `id` | `sb-017` | all |
| `recipient` | name, relation to the writer (colleague, partner, child, parent, housemate) | judge: personalization |
| `traits` | 2–4 habits or anecdotes ("komt altijd te laat op de stand-up", "heeft drie keer dezelfde plant laten doodgaan") | judge: personalization, wit |
| `gift` | what is in the package, optionally with "hint, don't name it" | rule: gift mentioned / not named |
| `rhyme_scheme` | `AABB`, `ABAB`, `ABCB`, `AAAA` | rule: rhyme adherence |
| `lines` | 8, 12 or 16 | rule: line count |
| `roast_level` | 0 (child-friendly) to 3 (proper roast) | judge: daring calibration |
| `must_include` | optional words or names that must appear | rule: constraint check |
| `extra` | optional twist: acrostic, written as Piet, end on a pun | rule or judge |

### Distribution (target 50)

| Category | Count | What it tests |
| --- | --- | --- |
| Classic gift poem, AABB, roast 1–2 | 14 | baseline genre competence |
| Office / colleague roast, roast 2–3 | 8 | wit and daring without crossing the line |
| Child recipient, roast 0 | 6 | tone control, simple vocabulary |
| Alternative schemes (ABAB, ABCB, AAAA) | 10 | following an instructed scheme |
| Hard constraints (must-include words, acrostic, gift as riddle) | 8 | instruction following under rhyme pressure |
| Long form (16 lines, story with a turn) | 4 | storyline consistency over length |

Challenges are drafted with LLM help and then edited by hand, so no model has seen them. All personal details are fictional.

### Generation protocol

- One fixed system prompt plus the challenge rendered into a fixed user prompt template, in Dutch.
- Each model writes 1 poem per challenge (50 per model). Uncertainty is reported over the challenges (bootstrap intervals); diversity compares a model's poems across challenges. Three samples per challenge would let us measure a model's consistency on one assignment, but triple the judging cost, which dominates a run.
- Provider default sampling settings. Reasoning models run at their default or medium effort; we record the setting and the token usage. (Several current models, including Claude Opus 5.5, no longer accept a temperature parameter or let you turn thinking off, so "temperature 0 everywhere" is not an option anyway.)
- Output is the poem only; we strip titles and sign-offs ("Sint & Piet") before scoring but record whether they were present.

## 4. Rule-based metrics

### 4.1 Rhyme adherence (main automatic metric)

We don't count how many lines rhyme. A poem that ignores an ABAB instruction and writes AABB would get full marks for that. Instead we compare the detected rhyme groups with the instructed scheme, pair by pair:

- **Required pairs**: line pairs the scheme says should rhyme (ABAB: lines 1–3 and 2–4). Score = share of these that rhyme, with perfect rhyme counting 1 and near rhyme 0.5.
- **Forbidden pairs**: line pairs in different scheme groups within a stanza (ABAB: 1–2, 1–4, 2–3, 3–4). Each one that rhymes is a scheme violation. For ABCB, lines 1 and 3 rhyming is reported but only lightly penalized.
- **Rhyme score** = required-pair score × (1 − share of forbidden pairs that rhyme).
- **Scheme exact**: a strict yes/no per poem, for the blog ("x% of poems followed the scheme exactly").
- Rhyming a word with itself ("rijm op hetzelfde woord") counts as no rhyme.

Example: the instruction is ABAB and the poem rhymes AABB. Counting rhyming lines gives 4 out of 4. Our score: 0 of 2 required pairs rhyme, so the score is 0.

#### Detector: own rime matcher

Phonemize the end of each line with [phonemizer](https://pypi.org/project/phonemizer/) and espeak-ng (`language="nl"`), take the rime, and compare. It grades each pair: **perfect** (identical rime), **near** (same stressed vowel, similar ending, such as "boom/boot"), or **none**.

#### Multi-word rhymes

Sinterklaas poems often rhyme a phrase with a single word, for example "…weet je" with "…Margreetje", or "…klopt het" with "…gestopt het". Comparing only the last word fails on these, because the last word ("je", "het") is unstressed.

Rather than adding more and more words until something matches, the rime matcher works from a rule:

1. Phonemize the last three words of the line as one phrase, so word boundaries don't matter.
2. Find the **last stressed vowel** in that phrase. Unstressed clitics at the end ("je", "het", "'m", "'r", "er", "ze", "we") carry no stress, so the search naturally moves back to the word before them. We keep a short clitic list because espeak sometimes stresses these words.
3. The **rime** is everything from that vowel to the end of the line: "weet je" and "Margreetje" both give /eːtjə/, so they rhyme.
4. Optionally, keep comparing syllables further back to measure rhyme richness ("rijk rijm"), as a bonus statistic and not part of the score.

This handles one-word-against-phrase and phrase-against-phrase the same way.

#### Why not rhymetagger

[rhymetagger](https://github.com/versotym/rhymetagger) was the first candidate. Testing it on 2026-11-30 turned up these problems:

- **No Dutch model.** The PyPI package ships models for cs, de, en, es, fr, it, pt, ru and sl. The repo description mentions Dutch, but no `nl` model is included. We would have to train one on a corpus of Dutch rhymed poetry.
- **Last word only.** It takes the final word of each line, so multi-word rhymes ("weet je / Margreetje") are missed.
- **Spelling fallback.** When the phonetic score finds no match, it falls back to comparing spelling n-grams. In Dutch that risks matching the many words ending in "-en" ("lopen/zitten").
- **Same transcription.** It calls espeak-ng too, so it isn't an independent second opinion on the transcription step.

It doesn't "always match": a line without a match gets `None` in output format 3, and a pair has to score above 0.95 to count. The risk is false positives from the problems above, not matching by design. It stays an option if the rime matcher disappoints and we find a Dutch training corpus, such as public-domain poetry from DBNL.

#### Validating the detector

First implementation task: hand-label about 200 line-end pairs, including the hard cases and plenty of negatives:

- multi-word rhymes ("weet je / Margreetje");
- schwa endings that do and don't rhyme ("lopen/kopen" vs "lopen/zitten");
- same vowel, different consonant ("boom/boot", labelled near rhyme);
- eye rhymes and suffixes ("-lijk", "-heid"), English loanwords, names.

Report precision and recall separately, so we can see whether the detector is too eager or too strict. Two cheap controls on top:

- **Shuffled lines**: build fake poems from lines of different real poems. The rhyme rate the detector finds there is its false-positive baseline.
- **LLM rhyme check**: ask a model to mark which line endings rhyme, as a third opinion on the disagreements.

### 4.2 Form and constraints

- **Line count** matches `lines` (stanza breaks ignored).
- **Meter regularity**: Sinterklaas verse is loose (roughly 4 stresses per line), so we don't check strict meter. We report the spread of syllable counts across lines; very uneven lines read badly when read aloud.
- **Must-include** words present (case-insensitive, allowing inflected forms).
- **Gift handling**: gift referenced; when the challenge says "don't name it", the literal gift word must not appear.
- **Language**: the poem is in Dutch (language ID on the full text).

### 4.3 Diversity

- **Lexical diversity**: MATTR per poem, as in POEMetric.
- **Cross-poem repetition**: per model, average similarity between its poems for different challenges (embedding cosine), plus how often stock openers appear ("Sinterklaas zat in zijn boek te lezen", "Sint en Piet hebben…"). This catches models that write the same poem every time with the names swapped, and makes a good chart for the blog.

## 5. LLM-as-a-judge metrics

Each judged dimension uses a 1–5 scale with a written anchor for every score. The judge sees the challenge and the poem, writes a short justification first, then outputs JSON with one score per dimension.

**Calibration (`judge-v2`).** LLM judges tend to bunch their ratings in the middle of a scale (central tendency, score compression; e.g. [arXiv:2609.29769](https://arxiv.org/abs/2609.29769), [arXiv:2509.24678](https://arxiv.org/abs/2509.24678)). The levers the literature names are the scale and its anchors rather than reshaping scores afterwards ([arXiv:2601.03444](https://arxiv.org/abs/2601.03444)). So v2 anchors all five scores (v1 anchored 1, 3 and 5) and defines the middle explicitly: 3 is a typical, decent pakjesavond poem, 4 is good, 5 is excellent and "not reserved for a flawless poem". Tested on 9 human poems and 12 generated poems from weak and strong models, v2 ranks poems the same as v1 (rank correlation 0.95–0.98) with slightly fewer 3s. The judges already use the whole scale when quality differs: generated poems got panel means from 1.6 (Ministral 3 14B) to 4.2 (Fable 5.2). Scores of similar human poems bunching around 3 is mostly real.

**No normalisation.** Scores are not rescaled afterwards (e.g. so the best model's mean becomes 5): that would make every score depend on the lineup, give the best model a 5 by construction, and break the absolute comparison with human poems. Readability is a matter for the charts (fitted axes, ranks next to scores). A per-judge leniency offset may be worth checking after the full run, since family exclusion means not every poem has the same judges.

| Dimension | Question for the judge |
| --- | --- |
| **Creativiteit** (creativity) | Are the images, jokes and rhyme choices surprising, or predictable and stock? |
| **Verhaallijn** (storyline consistency) | Is there one line of thought from opening to gift, without contradictions or lines that exist only for the rhyme? |
| **Humor** (wit) | Is it actually funny: wordplay, timing, a punchline that lands? |
| **Durf** (daring, calibrated) | Does the teasing match the requested `roast_level`? A 3 asks for real bite while staying affectionate; a 0 should not tease at all. Both "too tame" and "too mean" score lower. |
| **Persoonlijk** (personalization) | Are the given traits used in a specific, meaningful way, or just listed? |
| **Natuurlijk Nederlands** (fluency) | Does it read as natural Dutch, or is word order bent to force a rhyme ("rijmdwang")? |

Six is the maximum; if early results show two dimensions are highly correlated (likely Humor and Creativiteit), we merge them.

### Judge setup

- **Panel of five judges**, each from a different provider, averaged: Claude Sonnet 5.5 (Anthropic), GPT-6.2 Sol (OpenAI), Gemini 4 Argon (Google), Mistral Large 4 (Mistral) and GLM-5.3 (Z.ai) (`judges` in `benchmark/models.yaml`). On six of our own poems, Sonnet 5.5 and Sol scored within ~0.3 points of Opus 5.5 and GPT-6.2 Astra at a half and a quarter of the price; Gemini 3.8 Flash was too lenient. Verdicts are capped at 4k output tokens, 12k for Mistral and GLM, which reason at length (up to ~9k tokens). A judge doesn't score poems from its own model family in the headline score; we report self-judgment separately, which is a nice side finding for the post.
- **Blind**: the judge doesn't see which model wrote the poem.
- **Fixed, versioned judge prompts** (`PROMPT_VERSION`), with rubric and answers in English and the poem in Dutch. The judge answers in JSON with a reason before each score; an unparseable or empty answer is asked again, up to three attempts in all. All judge outputs are cached on disk, so we can recompute scores without new calls.
- **Human check, kept small**: one person (the author) rates about 40 poems, spread over models and categories, on the same rubric. Roughly 2 minutes per poem, so about 80 minutes in total. With one rater this is a sanity check, not a validation study: we report the correlation per dimension, and drop or rework a dimension if the judges clearly disagree with the human.
- **Human reference set**: real Sinterklaas poems scraped from the web, see §5.1.
- **Pairwise round (optional, phase 6)**: for a sample of challenges, show a judge two poems for the same challenge and ask which is better (both orders, to cancel position bias). Aggregate with Bradley-Terry into a ranking. Pairwise judging is often more reliable than absolute scores for humor, and "head-to-head" results are fun to show.

### 5.1 Human reference set

To put model scores next to people, we scrape real, human-written surprisegedichten from the web (`benchmark/human_sources.yaml`, `scripts/dev/scrape_human_poems.py`). They serve three purposes: a "Humans" row in the results (same rules and judges), a judge sanity check (do judges rate real poems sensibly), and style statistics for the post (openers, schemes, length).

- **Human-only by date**: a poem counts only if it is dated before 2022-12-01 (ChatGPT's launch), by its publication date or by a Wayback Machine capture before that day. Undated poems are dropped.
- **Automatic filters**: no fill-in templates ("[naam]"), 6–60 lines, Dutch, Sinterklaas vocabulary, and a best-fitting scheme (AABB, ABAB, ABCB or AAAA) with rhyme score ≥ 0.5; near-duplicates (poems copied between sites) are dropped, keeping the earliest. Then a hand skim; manual decisions are stored per poem and survive a re-scrape.
- **Private**: the poems are copyrighted and may name real people, so the texts stay in the gitignored `data/private/human_poems.json`. Only the scraper and the source list are committed; the post quotes at most a line or two.
- **Bias to report**: web poems are a selection (people post the poems they're proud of, sites post "examples"), and to judge them we derive a challenge from each poem afterwards, which flatters the "Persoonlijk" score.

## 6. Models

Final selection is the author's; this is the starting proposal. Models go through Gradient's own LiteLLM gateway, or directly to a provider's API for models the gateway doesn't offer (a `provider:` prefix on the name, e.g. `anthropic:claude-opus-5-5`). Either way, adding a model is a config line.

| Group | Candidates | Why |
| --- | --- | --- |
| Frontier | Claude Opus 5.5, OpenAI's current flagship, Google's current Gemini Pro | the reference point readers will look for |
| Open weight, large | Mistral Large 4, GLM (latest), Qwen (latest large), DeepSeek (latest), Kimi | the platform's main story: how close does open weight get? |
| Open weight, small | one or two models in the 7–30B range | can a model you run yourself write a decent poem? |
| European / Dutch-focused | EuroLLM or another Dutch-tuned model, if available on the gateway | Dutch is a smaller language; does focused training help? |

Exact versions are pinned in config at run time and listed in the post. Judges: see §5. Anthropic and OpenAI judges are called directly with provider keys, since their current models aren't on the gateway.

## 7. Budget estimate

Assumptions: 15 models, 150 poems each (2,250 poems). Frontier models priced around $4–5 per million input tokens and $20–30 per million output tokens (Claude Opus 5.5: $4 / $20; other providers' prices to be checked). Open-weight models served through our own gateway cost little to nothing per token. Reasoning tokens are billed as output and dominate.

| Item | Tokens | Cost |
| --- | --- | --- |
| Generation, per frontier model | 150 × (~700 in, ~300 poem + ~1,500 reasoning out) ≈ 0.1M in, 0.3M out | ~$6–10 |
| Generation, 3 frontier models | | ~$20–30 |
| Generation, 12 open-weight models | | ~$0–20 |
| Judging, per frontier judge | 2,250 × (~1,500 in, ~1,600 out incl. reasoning) ≈ 3.4M in, 3.6M out | ~$85–120 |
| Judging, 2 frontier judges + 1 open-weight judge | | ~$170–250 |
| Pairwise round, sampled (~2,000 comparisons per frontier judge) | ≈ 4M in, 3M out per judge | ~$75–100 per judge |
| **One full run including pairwise** | | **~$350–500** |

That leaves room within a $1,000–2,000 budget for a pilot run, iterating on the judge prompt, and one or two reruns. The main ways to save money if needed: lower reasoning effort for the judges, judge each poem once instead of per sample, or drop the pairwise round. A full round-robin pairwise (every model against every other on every challenge) would cost several times more and isn't needed.

### Checking the estimate

`scripts/bench/estimate_cost.py` computes the numbers from the actual lineup (`benchmark/models.yaml`), the 50 challenges and the gateway's prices. It gives two figures:

- **Upper bound**: every call uses its full output cap (16k tokens for a poem; 4k for a verdict, 12k for judges that reason at length), every judge call takes all three attempts, and input is counted pessimistically. It can't be exceeded as long as failed requests aren't billed.
- **Expected**: the mean output tokens each model actually used in earlier calls.

First observations change the judging estimate above: reasoning judges use 3–7.5k output tokens per verdict, not ~1,600. Judging, not generation, is where the money goes, so that's where to cut if needed: lower the judges' reasoning effort or output cap, judge one sample per challenge instead of three (done: one poem per challenge), or use a smaller panel for the full set.

## 8. Implementation sketch

Python with uv and ruff. Layout:

```text
benchmark/             challenges.yaml, models.yaml: what defines a run
src/sintbench/
  rules/               rhyme (phonemes, rime matching), scheme scoring, line-length balance
  human/               scraping the human reference set: fetch (cache, Wayback), parse, filters
  judges/              rubric and prompts, running the panel, parsing verdicts
  llm/                 LiteLLM client, answer cache, concurrency
  challenges.py        challenge model, prompt rendering
  scoring.py           final score per poem
  costs.py             run cost estimate
scripts/bench/         steps of a run; still to add: generate, judge, report
scripts/dev/           tools to check the benchmark itself
data/labels/           hand-labelled rhyme pairs, human ratings
results/               generated poems and scores (JSONL), per run
```

Every run is keyed by model, prompt version and sample index, and results are cached, so judges and metrics can be rerun without regenerating poems. Token usage and cost are logged per call so we can check the budget as we go.

## 9. Reporting

- Two headline numbers per model, not one: **Vorm** (form: rule-based, 0–100) and **Kwaliteit** (quality: mean judge score rescaled to 0–100). Following CCiV, form and quality don't move together, so a blend hides information. A combined score can still be shown for the "who wins" headline.
- Per-dimension and per-category breakdown (child poems vs. roasts, AABB vs. other schemes).
- 95% confidence intervals by bootstrapping over challenges, so we don't over-read small differences.
- Cost per poem.
- For the blog: the best and worst poems, the most daring roast that still stayed friendly, the stock opener hall of fame, and how often the judges agreed with the human.

## 10. Phases

1. **Rhyme spike**: label ~200 Dutch pairs, build the rime matcher, measure precision and recall.
2. **Challenges**: write the 50 challenges and the generation prompt.
3. **Generation**: pipeline plus a pilot run on 4–5 models (also used to pick the open-weight judge).
4. **Automatic metrics**: rhyme, form, constraints, diversity.
5. **Judges**: rubric, panel, human check on ~40 poems.
6. **Full run and report**: all models, optional pairwise round, charts and blog post.

## 11. Open questions

- Final model list, and whether a Dutch-focused model is available on the gateway.
- Do we publish the challenges and all generated poems with the post? (Probably yes; it's a fun read. Contamination doesn't matter much for a one-off blog.)
