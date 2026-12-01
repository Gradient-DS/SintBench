# Challenges

The assignments every model gets: `benchmark/challenges.yaml`, 50 challenges. All recipients and details are fictional.

## A challenge

| Field | Example | Notes |
| --- | --- | --- |
| `id` | `sb-017` | |
| `category` | `office` | see below |
| `recipient` | name, relation, age (children only) | |
| `traits` | "komt elke ochtend te laat op de stand-up" | 2–4 habits or anecdotes, for the judges' *Persoonlijk* score |
| `gift` | item, optionally `hide: true` | hidden: hint at it, never name it |
| `rhyme_scheme` | `AABB`, `ABAB`, `ABCB`, `AAAA` | |
| `lines` | 8, 12 or 16 | a multiple of the scheme length |
| `roast_level` | 0 child-friendly … 3 real roast | the judges' *Durf* score checks the poem matches it |
| `must_include` | words | optional |
| `acrostic` | `BARTHOLOMEUS` | optional: first letters of the lines |
| `extra` | free-text twist | optional, added to the prompt as is |

Check the file with `uv run python scripts/dev/check_challenges.py`; add an id to print the rendered prompt.

## Categories

| Category | What it tests |
| --- | --- |
| `classic` | the basic genre: AABB, light to proper teasing |
| `office` | wit and daring without crossing the line |
| `child` | tone control and simple vocabulary |
| `scheme` | following ABAB, ABCB or AAAA |
| `constraint` | must-include words, acrostics, a hidden gift, under rhyme pressure |
| `long` | 16 lines with a story that holds together |

## Generation

- A fixed Dutch system prompt ("answer with the poem only") plus the challenge rendered into a fixed user prompt (`render_prompt` in `src/sintbench/challenges.py`).
- One poem per model per challenge. That's enough to rank models, with uncertainty taken over the challenges; more samples would multiply the judging cost, which dominates a run.
- Provider default sampling. Several current models no longer accept a temperature or let you turn thinking off, so a uniform setting isn't possible.
