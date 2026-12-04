# Brief 277: pre-registration (written 2026-12-04, before the fresh sample is drawn, before any label, before any change to the rules)

Code under test (old): `flow/req_style.py` and `flow/req_style_rules.yaml` at `origin/main` 1ab1c054 (rules version 1.0). The rules stay advisory (a finding is a question, never a refusal).

## Targets (on the fresh sample, pass 1 labels only)

- REQ-STYLE-08 (negative) recall of the new code at least 0.85.
- REQ-STYLE-01 (vague word) recall of the new code at least 0.70.
- No rule's precision below 0.90 on the fresh sample. A rule with fewer than 5 labelled positives gets counts only (no recall claim, and no precision claim against the 0.90 line; the counts are shown).
- A target not met is reported as not met, first, in plain words. No threshold, word list or pattern is changed after the fresh sample's findings are seen; a miss found there goes to a later brief.

## Fresh blind sample

- 60 statements drawn with `tools/req_style/score_labels.py --draw --seed 277 --n 60 --exclude <the 269 sample>`: the corpus rows sorted by (design, id) (397 rows; the corpus count is unchanged since brief 269), the 40 rows of the seed-269 sample removed
  (the 40 are rebuilt with `random.Random(269).sample` over the same sorted rows), then `random.Random(277).sample(rest, 60)`.
- Labelled by the executor model (Sonnet 5.5), **not a human**, for REQ-STYLE-01 to REQ-STYLE-09 (yes/no, reading the statement and `docs/requirements_style.md` only) **before the old or the new code is run on the fresh statements** and before any finding for them is read.
  The labels and their timestamp are committed (public: the statements are this repository's own requirement text) before any change to `flow/req_style.py` or the rules file.
- The labeller is not independent of the code's author (same session) and has read the 269 report, so it knows the known gaps. It reads the 60 statements to label them; the rule changes below are specified from the 269 development set and the corpus, and
  **the fresh statements are not used to tune anything**. Labelling conventions fixed now:
  - Negative (08): the statement says what must not happen, is not so, or is absent: "shall not", "never", "cannot", "does not", "no X" (absence), "nothing", "none", "not" negating a verb or participle. Numeric bounds written "no more than", "not less than", "at most" are not negatives.
  - Vague (01): a word or phrase in the sentence that names no value a check can measure (weak modal, fuzzy adjective or adverb, filler), judged in its sentence. A word that is exact in its sentence ("32 bits long", "active high") is not vague.
  - Pronoun (07): "it", "they", "this" and the like used as a pronoun; an all-caps parameter or signal name is not one.
  - The other rules as in `docs/requirements_style.md`.
- Scored: old code and new code on the fresh 60 (pass 1 labels only; no pass 2 is made for the fresh set), per rule TP/FP/FN/TN, precision and recall with a Wilson 95% interval. Separately on the 269 sample (labels from the private knowledge repository, pass 1),
  reported as the **development set**: the new rules were built looking at its misses, so it is not evidence.
- Corpus: `python -m flow.req_style --corpus` old and new, changed counts per rule (rows breaking each rule).

## Rule changes intended (rules version 1.0 to 1.1)

1. **REQ-STYLE-08 negatives.** Add "no" before a noun (absence), "nothing", "none", "nobody", "nowhere" and "not" before a verb or participle ("not proved", "not counted", "not by proof"). Excluded: "no more/less/fewer/greater than", "not more/less/fewer/greater than",
   "not exceed", "not later/earlier than", "or not", "if not", "not only", "no." as an abbreviation, a quoted or backticked name. The match shown is the first negation found.
2. **REQ-STYLE-01 vague words.** Add a short closed list of size and degree words that no check can measure without a number: `small`, `large`, `big`, `short`, `tiny`, `huge`, `slight`, `slightly`, `minor`, `major`, `enough`, `excessive`, `excessively`, `too`
   (INCOSE-style guidance on vague terms, in our own words: a size adjective with no number leaves two readers two values). Deliberately **not** added: `long`, `high`, `low`, `wide`, `deep` (exact in "32 bits wide", "active high", "N bits long", already counted words).
   The list is in the code as `VAGUE_SIZE` and in the rules file; the words leave the "doubtful" list.
3. **REQ-STYLE-07 pronouns.** An all-caps token of two or more letters (`IT`, `THIS`) is an identifier, not a pronoun; backticked names are already blanked.
4. **REQ-STYLE-01 false alarms.** "rather" is vague only when not followed by "than" (drop "rather than"); "about" is vague only before a number (`about 10`, `about 5 ns`), not as a preposition ("about the clock").
5. **REQ-STYLE-05 list values.** A number that is a setting in a list (the head of a comma list of numbers, a number in `{...}`, a number after `X in` or `∈`) is a parameter, not a quantity.

Each change gets a fixture test (one hit, one clean) in `flow/tests/test_277_req_style.py`. No prompt text changes (no knowledge-repository PR, no re-pin). The rules file version becomes 1.1 and `docs/requirements_style.md` follows.

## Known threats, stated in advance

- 60 statements, nine rules; most rules have few positives and wide intervals, and several cannot be assessed.
- One reader (the executor model) labels, having read the previous report; agreement with one reader, not accuracy against a human.
- The corpus is mostly the arithmetic library's long test-plan statements; the sample inherits that.
- A closed word list raises recall on the words in it and cannot find a vague word that is not listed; recall against a labeller who judges any vague word is bounded by the list.
