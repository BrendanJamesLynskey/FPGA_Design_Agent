# Brief 277: requirement-style rules, the known misses and false alarms, scored on a fresh blind sample

Result first, in plain words. **One of the two targets was met on the fresh sample, one was not, and the precision floor was not met.** The negative rule (REQ-STYLE-08) now finds all 40 of the 40 negative statements the labeller marked (recall 1.00, interval 0.91 to 1.00; it was 0.52 before, 21 of 40). The vague-word rule (REQ-STYLE-01) found 1 of the 5 statements the labeller marked as vague (recall 0.20, interval 0.04 to 0.62; target 0.70, **not met**; before it found none of the 5). Precision on the fresh sample is below the 0.90 floor for two rules with five or more positives: REQ-STYLE-01 (0.25, 1 of 4 flags right) and REQ-STYLE-07, pronouns (0.78, 28 of 36). REQ-STYLE-05 (a number with no unit) had one labelled positive and flagged ten statements wrongly, so it is counts only (0 right of 10); the changes made to it did not touch those ten.

The labeller is the executor model (Sonnet 5.5), **not a human**. It labelled the 60 statements before the old or the new code was run on them (commit order below), it read the brief-269 report first and knows the known gaps, and it is not independent of the code's author. The figures are agreement with one reader, on 60 statements, of which the vague-word rule has five positives.

Pre-registration: [PREREG.md](PREREG.md) (committed and pushed before the sample was drawn and before any rule change). Labels: [labels60.json](labels60.json), sample: [sample60.json](sample60.json) (public: the statements are this repository's own requirement text). Code: [flow/req_style.py](../../flow/req_style.py), rules [flow/req_style_rules.yaml](../../flow/req_style_rules.yaml) (version 1.1), text [docs/requirements_style.md](../../docs/requirements_style.md), tests [flow/tests/test_277_req_style.py](../../flow/tests/test_277_req_style.py). Nothing touched a board, a model or Vivado.

Commit order (the order is the evidence that the labels came first): `3fe358cf` pre-registration, `bd805cd2` sample and labels (labelled 2026-12-04T07:19:08Z, pushed 07:19:13Z), then the rule changes.

## What changed (rules 1.0 to 1.1)

| Rule | Change |
|---|---|
| REQ-STYLE-08 negative | also "no X" (absence), "nothing", "none", "nobody", "nowhere", and "not" before a verb or participle ("not proved", "not by proof"). A numeric bound is not a negative: "no more/less/fewer than", "not more/less than", "or not", "if not", "not only", "not yet", "no." as an abbreviation. |
| REQ-STYLE-01 vague | a closed list of fourteen size and degree words: small, large, big, short, tiny, huge, slight, slightly, minor, major, enough, excessive, excessively, too. Left out on purpose: long, high, low, wide, deep (exact in "32 bits wide", "active high"). "rather than" is no longer vague ("rather" alone is); "about" is vague only before a number ("about 10 ns"), not as a preposition. |
| REQ-STYLE-07 pronoun | an all-caps token (`IT`, `THIS`) is a name, not a pronoun. |
| REQ-STYLE-05 unit | a number that is a setting in a list is not a quantity: after a label and a colon (`lerp: 2; poly2: 3`), the head of a comma list (`8, 12 and 16`), inside `{...}`, after `W in` or `∈`. |

The size words follow common guidance on vague terms (a size adjective with no number leaves two readers two values), in our own words; the INCOSE guide itself was not read. Each change has a hit and a clean fixture in the test file. No prompt text changed, so there is no knowledge-repository PR and no re-pin.

## Fresh sample (60 statements, seed 277, pass 1 labels only)

Drawn with `score_labels.py --draw --seed 277 --n 60 --exclude <the seed-269 sample>`: 397 corpus rows sorted by (design, id), the 40 rows of seed 269 removed, then 60 drawn.
TP/FP/FN per rule, precision and recall (recall only where the labelled positives are 5 or more). Old is `origin/main` 1ab1c054 (rules 1.0), new is this branch.

| Rule | labelled positives | old TP/FP/FN | old precision | old recall | new TP/FP/FN | new precision | new recall |
|---|---|---|---|---|---|---|---|
| REQ-STYLE-01 vague | 5 | 0/9/5 | 0.00 | 0.00 | 1/3/4 | 0.25 | 0.20 |
| REQ-STYLE-02 escape | 0 | 0/0/0 | - | - | 0/0/0 | - | - |
| REQ-STYLE-03 and/or | 0 | 0/0/0 | - | - | 0/0/0 | - | - |
| REQ-STYLE-04 compound | 53 | 50/0/3 | 1.00 | 0.94 | 50/0/3 | 1.00 | 0.94 |
| REQ-STYLE-05 unit | 1 | 0/10/1 | 0.00 | n/a (under 5) | 0/10/1 | 0.00 | n/a (under 5) |
| REQ-STYLE-06 range | 2 | 1/0/1 | 1.00 | n/a (under 5) | 1/0/1 | 1.00 | n/a (under 5) |
| REQ-STYLE-07 pronoun | 28 | 28/9/0 | 0.76 | 1.00 | 28/8/0 | 0.78 | 1.00 |
| REQ-STYLE-08 negative | 40 | 21/0/19 | 1.00 | 0.53 | 40/0/0 | 1.00 | 1.00 |
| REQ-STYLE-09 cross-reference | 40 | 35/0/5 | 1.00 | 0.88 | 35/0/5 | 1.00 | 0.88 |

Intervals (Wilson 95%), new code: REQ-STYLE-08 precision 0.91 to 1.00 and recall 0.91 to 1.00; REQ-STYLE-01 precision 0.05 to 0.70 and recall 0.04 to 0.62; REQ-STYLE-07 precision 0.62 to 0.88. EARS pattern agreement 57 of 60, same for old and new (the classifier was not changed).

Targets as pre-registered: negatives recall at least 0.85, **met** (1.00). Vague recall at least 0.70, **not met** (0.20). No rule's precision below 0.90: **not met** for REQ-STYLE-01 (0.25) and REQ-STYLE-07 (0.78); REQ-STYLE-05 is counts only.

What the vague-word miss is: the five statements the labeller marked vague carry "at once", "unsafe", "handled", "small" and "large" (one statement), and "light" (load). Only the statement with "small" and "large" is on the closed list. The others are the kind of word the design leaves to the model judge ("handled", "unsafe", "immediately"-type words) or are not listed. A closed list short enough to be safe cannot find every vague word, so recall against a reader who judges any word is bounded by the list; this sample's five positives make the figure coarse (one more hit is 0.40).

## Development set (the 40 statements of seed 269; not evidence)

The new rules were built looking at this set's misses (brief 269's known gaps), so these numbers show that the changes do what they were written to do, not that they generalise. Labels are brief 269's pass 1 (private, in the knowledge repository).

| Rule | old TP/FP/FN | old precision | old recall | new TP/FP/FN | new precision | new recall |
|---|---|---|---|---|---|---|
| REQ-STYLE-01 vague | 3/4/6 | 0.43 | 0.33 | 7/1/2 | 0.88 | 0.78 |
| REQ-STYLE-05 unit | 1/2/1 | 0.33 | n/a | 1/1/1 | 0.50 | n/a |
| REQ-STYLE-07 pronoun | 11/10/0 | 0.52 | 1.00 | 11/9/0 | 0.55 | 1.00 |
| REQ-STYLE-08 negative | 12/0/11 | 1.00 | 0.52 | 23/0/0 | 1.00 | 1.00 |

Rules 02, 03, 04, 06 and 09 are unchanged on this set. With the labeller's second pass of brief 269 (made after reading findings) pronoun precision on the development set is 1.00 for the new code (20 of 20), because the remaining nine "false" pronoun flags were the labeller's own misses; that is the same reading as brief 269's.

## Counts over the whole corpus (397 requirements, code only)

Rows that break each rule, old code against new ([corpus_changes.json](corpus_changes.json)). A change in a count is a change in what the rule reads, not a change in the designs.

| Rule | old | new | gained | lost |
|---|---|---|---|---|
| REQ-STYLE-01 vague | 72 | 71 | 30 | 31 |
| REQ-STYLE-02 escape | 3 | 3 | 0 | 0 |
| REQ-STYLE-04 compound | 311 | 311 | 0 | 0 |
| REQ-STYLE-05 unit | 65 | 62 | 0 | 3 |
| REQ-STYLE-06 range | 6 | 6 | 0 | 0 |
| REQ-STYLE-07 pronoun | 201 | 197 | 0 | 4 |
| REQ-STYLE-08 negative | 125 | 230 | 105 | 0 |
| REQ-STYLE-09 cross-reference | 212 | 212 | 0 | 0 |

Requirements with at least one finding: 343 before, 354 now. REQ-STYLE-03 and REQ-STYLE-10 stay at 0. The negative count nearly doubles (230 of 397), consistent with the recall figure: the old rule missed half of what a reader calls a negative, mostly "no" and "not" in the arithmetic library's long test statements.

## Second reader (added after merge, 2026-12-04)

A second model (Haiku 5.5) labelled the same 60 statements blind: it saw only the statement texts and a short rule sheet with no word lists ([second_reader/reader_instructions.md](second_reader/reader_instructions.md)), never the first labels, the code or its findings. Still a model, not a human.

| Rule | First reader positives | Second reader positives | Both | Agreement | Cohen's kappa | Code v1.1 against the second reader: TP / FP / FN |
|---|---|---|---|---|---|---|
| 01 vague | 5 | 5 | 3 | 0.93 | 0.56 | 0 / 4 / 5 |
| 04 compound | 53 | 43 | 43 | 0.83 | 0.50 | 40 / 10 / 3 |
| 05 no unit | 1 | 9 | 1 | 0.87 | 0.18 | 1 / 9 / 8 |
| 06 no tolerance | 2 | 3 | 2 | 0.98 | 0.79 | 1 / 0 / 2 |
| 07 pronoun | 28 | 19 | 18 | 0.82 | 0.62 | 19 / 17 / 0 |
| 08 negative | 40 | 37 | 37 | 0.95 | 0.89 | 37 / 3 / 0 |
| 09 cross-reference | 40 | 41 | 39 | 0.95 | 0.89 | 35 / 0 / 6 |

Rules 02 and 03 had no positives from either reader. Reading: the negative-rule result holds against an independent reader (recall 1.00, precision 0.93). The vague-word rule does not: the code finds none of the second reader's five. The readers disagree most on units (05) and on what counts as a pronoun (07), so those rules' precision figures depend on the reader. Correction (2026-12-04, PR after #411): the second-reader label file first carried the first labeller's note fields (labelling time, code state and a list of vague positives); those fields now describe the second reader. The labels themselves are unchanged. Records: [second_reader/labels60_second_reader.json](second_reader/labels60_second_reader.json), [second_reader/scores_code_v1_1_vs_second_reader.json](second_reader/scores_code_v1_1_vs_second_reader.json).

## Records

- [PREREG.md](PREREG.md), [labels60.json](labels60.json), [sample60.json](sample60.json): the plan, the labels (with the labelling time) and the sample.
- [scores_fresh_old.json](scores_fresh_old.json), [scores_fresh_new.json](scores_fresh_new.json): the fresh-sample scores. [scores_dev_old.json](scores_dev_old.json), [scores_dev_new.json](scores_dev_new.json), [scores_dev_new_pass2.json](scores_dev_new_pass2.json): the development set.
- [corpus_old.json](corpus_old.json), [corpus_new.json](corpus_new.json), [corpus_changes.json](corpus_changes.json): the whole-corpus runs and the changed counts per rule.
- [summary.json](summary.json): the numbers the site reads, rebuilt by [collect277.py](collect277.py).

## Known gaps and limits

- **Vague-word recall is below target and cannot be fixed by a short closed list alone.** Four of the five fresh positives are words outside the closed list. Widening the list to "light", "unsafe", "handled" or "at once" would raise recall and cost precision (several are exact in other sentences); that is a later decision and was not made after the fresh sample was seen.
- **REQ-STYLE-01 precision is 0.25 on the fresh sample**: three of the four flags are the weak modal "could" in "the conventions that a user could guess wrong", which the labeller read as description, not a requirement of the design. The modal rule was not part of this brief.
- **REQ-STYLE-05 precision is 0 on the fresh sample (10 flags, 1 positive).** The ten are numbers that name a brief, a decision, a version or a count with no noun ("brief 191", "owner decision 24", "Icarus 14", "28 in all", "99.9th", "1.0"); the list-value change did not address them. Not tuned after the fact; a later brief can add them from this record.
- **Pronoun precision 0.78 (fresh):** of the eight flags the labeller did not mark, three are "this requirement" (a determiner, which the labeller did not read as a pronoun and the rule does), and the rest read, on a second look, as real pronouns the labeller missed ("its stated depth", "they are measured"). No second labelling pass was made on the fresh set (pre-registered), so the pass 1 figure stands; the same effect was seen in brief 269.
- **One labeller, 60 statements.** Rules 02 and 03 have no positive, rules 05 and 06 have one and two, and the vague rule five. The labeller had seen the 269 report and the list of known gaps when it labelled; the rule changes were written from the 269 development set, not from the fresh statements, but the labeller did read those 60 statements before writing code and cannot say that this left no trace. A blind re-label by another reader is the check.
- **Corpus mix.** The 397 statements are mostly the arithmetic library's long test statements; negatives are very common there ("no", "not", "never" in a long evidence sentence), so the recall figure is for that kind of text, not for a user's short requirement.
- **Gold label conventions** (stated in PREREG): "shall not exceed" is a negative, "no more than" is not; "this requirement" is not a pronoun; a time with no tolerance (a measured 400 s) is a rule 06 positive.
- **No model judgement was scored** and the style judge's prompt did not change.

## Reproduce

No step below uses a model. The fresh labels are in this folder; the development labels are private (brief 269).

```
python tools/req_style/score_labels.py --draw sample269.json                                        # the seed-269 sample
python tools/req_style/score_labels.py --draw --seed 277 --n 60 --exclude sample269.json results/277_req_style_recall/sample60.json
python tools/req_style/score_labels.py results/277_req_style_recall/labels60.json results/277_req_style_recall/sample60.json --out results/277_req_style_recall/scores_fresh_new.json
python -m flow.req_style --corpus --json results/277_req_style_recall/corpus_new.json
python results/277_req_style_recall/collect277.py
python -m pytest -q flow/tests/test_277_req_style.py flow/tests/test_269_req_style.py agent/tests/test_269_style_step.py
```

The old figures come from running the same commands at `origin/main` 1ab1c054 (git worktree of that commit).

## Afterwards

Brief 281 reworked rules 01, 05 and 07 from this folder's labels and both readers' marks (rules 1.2) and scored them on a second fresh sample: [results/281_req_style_rework](../281_req_style_rework/README.md).
