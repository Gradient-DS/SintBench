# Scoring

How a poem gets its scores: rhyme and length by rules, quality by a judge panel, and one final score.

## Rhyme

Rhyme is checked on sound, not spelling. The last three words of each line are converted to phonemes with espeak-ng (bundled, no system install). The **rime** runs from the last stressed full vowel to the end of the line, across word boundaries. So a phrase can rhyme with a word: "weet je" and "Margreetje" both end in /eːtjə/. Unstressed clitics at the end ("je", "het", "'m") are skipped when looking for the stressed vowel.

A pair is a **perfect** rhyme (same rime), a **near** rhyme (same stressed vowel, similar ending: "boom/boot") or **none**. Rhyming a word with itself ("morgen/morgen") counts as none. espeak sometimes stresses the wrong syllable, mostly in names. To allow for that, a pair also counts as perfect when one line's rime matches the end of the other.

On 136 hand-labelled pairs (`data/labels/rhyme_pairs.csv`, run `scripts/dev/eval_rhyme.py`), the checker gets 97.8% of rhyme/no-rhyme decisions right, with no false positives. English loanwords are its weak spot.

We didn't use [rhymetagger](https://github.com/versotym/rhymetagger): it ships no Dutch model, compares only the last word, and falls back to spelling, which matches every Dutch word ending in "-en".

## Rhyme scheme

The score measures whether the poem follows the scheme it was given, not how many lines rhyme. A poem that writes AABB when asked for ABAB would otherwise score full marks.

The scheme repeats over the poem; each repetition is a stanza. Within a stanza:

- **Required pairs:** lines with the same letter must rhyme. A perfect rhyme earns 1, a near rhyme 0.5.
- **Forbidden pairs:** lines with different letters must not rhyme perfectly.
- **Rhyme score** = share of credit on the required pairs × (1 − share of forbidden pairs that rhyme).

A letter that occurs once per stanza has no partner and becomes a **free line**: ABCB is scored as `xBxB`, so lines 1 and 3 may rhyme or not. A poem can have its own scheme, such as `ABBCC` for an opening line followed by couplets (`scoring_scheme` in `src/sintbench/rules/scheme.py`).

## Poems without a given scheme

Human poems weren't given a scheme and mix forms freely, so they get a different test (`detect_scheme` in `src/sintbench/rules/scheme.py`): every line should rhyme with a line at most two lines before or after it. Couplets, cross rhyme and runs like AAABBB all count; a line without a partner nearby, like the B in AABCC, scores 0. The rhyme score is the mean credit over the lines. Model poems are always scored on the scheme they were asked for.

## Line count

A poem is scored against the number of lines it was asked for.

- **Extra lines** are forgiven: the poem is scored on the consecutive lines that follow the scheme best, so a title, a preamble ("Hier is het gedicht:") or a signature doesn't shift every stanza. `scores.csv` records how many lines were left out (`lines_dropped`). Lines without a word, like `---`, never count.
- **Missing lines** count as failed pairs, for rhyme and for length balance. Half a poem scores half.

## Length balance

Rhyming lines should be about equally long: a short line rhyming with one three times as long reads like a stumble. Length balance is the share of rhyme pairs whose syllable counts differ by at most 3.

## Judges

Five judges from different providers score every poem 1–5 on six dimensions:

| Dimension | Question |
| --- | --- |
| Creativiteit | Are images, jokes and rhyme choices surprising, or stock? |
| Verhaallijn | Is there one line of thought from opening to gift, without filler lines? |
| Humor | Is it actually funny? |
| Durf | Does the teasing match the requested level? Too tame and too mean both score lower. |
| Persoonlijk | Are the recipient's details used, or just listed? |
| Natuurlijk Nederlands | Natural Dutch, or word order bent to force a rhyme (rijmdwang)? |

- **Blind:** a judge sees the assignment, the teasing level and the poem, never the model.
- **No self-judging:** a judge sits out poems from its own model family.
- **Reason first:** the judge writes a short reason before each score, in JSON. An unusable answer is asked again, three attempts in all.
- **Versioned prompts:** `PROMPT_VERSION` in `src/sintbench/judges/rubric.py`. Rhyme and form are left to the rules.
- **The panel** (`judges` in `benchmark/models.yaml`) uses cheaper models from each provider wherever they scored about the same as the provider's flagship. Gemini Flash was dropped as too lenient.

**Calibration.** LLM judges tend to bunch scores in the middle of the scale. The literature's fix is the scale and its anchors, not reshaping scores afterwards. So every score from 1 to 5 has a written anchor, and the prompt defines the middle: 3 is a typical, decent poem, 4 is good, 5 is excellent but not reserved for perfection. On poems of clearly different quality, the judges use the whole scale.

**Judge offsets.** Judges differ in how harsh they are: on the same poems one judge averaged 2.4 and another 3.5. Because a judge sits out its own family, a raw panel mean would depend on which judge was missing. So for every dimension we fit score = poem quality + judge offset over all poems of the run (`judge_offsets` in `src/sintbench/scoring.py`), and take each judge's offset off before averaging. `scores.csv` has the centred score (`judges`) and the raw one (`judges_raw`); `run.json` has the offsets; `verdicts.jsonl` keeps the scores as given.

**No rescaling.** Beyond those offsets, scores are not reshaped afterwards, for example so the best model's mean becomes 5. That would make every score depend on the lineup and break the comparison with human poems.

## Final score

Each part goes on a 0–1 scale; the judges' overall mean maps 1→0 and 5→1. The final score, 0–100, is a weighted mean: **30% rhyme, 10% length balance, 60% judges.** Rhyme gets a large share because it's the craft the genre is judged on first. A poem that wasn't written (failed call, empty answer, or reasoning that can't be separated from the poem) or that got no judge verdict scores 0, so failing on a challenge never raises a model's mean. `status` in `scores.csv` says which; run again to retry those calls before publishing.

## Not built yet

- Constraint checks (must-include words, hidden gift not named, acrostic) as scores.
- Diversity: repetition across a model's poems, stock openers.
- A pairwise round (two poems for the same challenge, which is better).
- A check of the judges against human ratings.

## Related work

- POEMetric, [arXiv:2604.03695](https://arxiv.org/abs/2604.03695): rule-based form plus 1–5 LLM and human judgments for English poetry; LLMs do well on form, poorly on creativity.
- CCiV, [arXiv:2602.14081](https://arxiv.org/abs/2602.14081): form and artistic quality correlate weakly, so we report them separately before combining.
- On judge scores bunching mid-scale: [arXiv:2609.29769](https://arxiv.org/abs/2609.29769), [arXiv:2509.24678](https://arxiv.org/abs/2509.24678), [arXiv:2601.03444](https://arxiv.org/abs/2601.03444).
