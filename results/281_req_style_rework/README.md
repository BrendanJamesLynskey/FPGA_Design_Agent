# Brief 281: requirement-style rules 01 (vague), 07 (pronoun) and 05 (unit), reworked against a second fresh blind sample

Result first, in plain words. **Two of the four pre-registered targets were met and two were not.** On a second fresh sample of 60 statements (seed 281), scored against the executor's own pass-1 labels: the vague-word rule (REQ-STYLE-01) found 8 of the 8 statements labelled vague (recall 1.00, target 0.60, **met**) but 6 of its 14 flags were wrong (precision 0.57, target 0.70, **not met**); the pronoun rule (REQ-STYLE-07) found 22 of 22 (recall 1.00, target 0.90, **met**) with 9 wrong flags out of 31 (precision 0.71, target 0.85, **not met**). The unit rule (REQ-STYLE-05) is counts only (1 labelled positive, 1 found, 1 wrong flag) and it flagged **no** brief, decision, version or PR number, as pre-registered.

Two things to read before trusting any of those figures. (1) **On this sample the old rules already did about as well as the new ones**, because 277's closed size-word list covers "small" and "large", which are most of what this labeller marked: old rule 01 recall 0.88 (7 of 8), new 1.00; old and new rule 07 are identical on it (22/9/0). The visible gain on the fresh sample is rule 05, wrong flags 6 down to 1. The reworked rules do better on the development sets (below), which are not evidence. (2) **All 9 wrong pronoun flags and 3 of the 6 wrong vague flags are, on a second look, the labeller's own misses** (for example "prove the latency rather than assume it", five times; "its stated depth"; "may follow"; "several rejects"). They are listed in [posthoc_label_misses.json](posthoc_label_misses.json) and are **post-hoc, not evidence**: the pre-registered pass-1 labels stand. Counting them would give pronoun precision 1.00 and vague precision 0.79, but a model that made the misses once is no reason to trust its second look; the planner's independent second reader is the check.

The labeller is the executor model (Sonnet 5.5), **not a human**, and is not independent of the code's author. It labelled the 60 statements, using [the 277 reader sheet](../277_req_style_recall/second_reader/reader_instructions.md) as the definitions (no word lists), **before any code ran on them** (commit order below). It had read the 277 report and both readers' labels. The planner runs an independent second reader after hand-back; this brief did not.

Pre-registration: [PREREG.md](PREREG.md). Sample: [sample60.json](sample60.json). Labels: [labels60.json](labels60.json). Code: [flow/req_style.py](../../flow/req_style.py), rules [flow/req_style_rules.yaml](../../flow/req_style_rules.yaml) (version 1.2), text [docs/requirements_style.md](../../docs/requirements_style.md), tests [flow/tests/test_281_req_style.py](../../flow/tests/test_281_req_style.py). Nothing touched a board, a model or Vivado; the prompt text did not change.

Commit order (the order is the evidence that the labels came first): `3b82bb57` pre-registration (pushed 2026-12-04T13:19:52Z), `de8ce187` sample and labels (labelled 2026-12-04T13:21:13Z), then the rule changes.

## What changed (rules 1.1 to 1.2)

The rules were built from the **development sets only**: the seed-269 sample (pass 1 and pass 2 labels, private, knowledge repository) and the seed-277 sample with **both** 277 readers' labels, plus the misses 277's README lists. Never from the new sample.

| Rule | Change |
|---|---|
| 01 vague | Added the words readers marked on those four label sets: "at once", "unsafe", "stale", "loose", "loud", "handled". Added two patterns: a degree on a measurable thing with no figure ("so slow", "so large"; "light load", "heavy traffic") and a comparative of a size or speed with nothing to compare against ("wider points are covered by simulation"; not when "than" follows within five words, not when a number is within three words, not "no longer"). "could", "might" and "would" inside a description (after "that", "which", "who" or "user" in the same clause) are no longer read: this removes all four of 277's false alarms ("the conventions that a user could guess wrong"). Still read when the modal is the requirement ("The device might drop a frame"). |
| 07 pronoun | A pronoun is flagged only when it stands for a noun: "this", "these", "those" before a noun are determiners ("this requirement") and are not read; "it" with no referent is not read ("make it possible", "it is possible that", "it takes 3 clocks", "it follows"); "such" is no longer read; all-caps names stay excluded (277). |
| 05 unit | Not read: brief, decision, PR, issue, equation, section and similar numbers; a product version ("Icarus 14", "SoupBinTCP 3.00"); an ordinal ("99.9th", which was read as "99"); a tally ("28 in all"); a fraction of full scale ("1.0", "0.95"); the bound of a parameter ("W_IN up to 9"). |

Each change has fixture tests (a hit, a clean, and each 277 second-reader false-alarm pattern) in the test file.

**The brief asked for rule 07 to flag only a genuinely unclear referent. That was not done.** Code cannot tell an unclear referent from a clear one (the two 277 readers disagreed on about a third of the flags, and on the same sentence), so the rule flags every pronoun that stands for a noun and drops only the classes that are not pronouns (determiners, expletives, names). The labels follow the same reading. A consequence is that the rule still raises "it" where a reader sees the noun at once, so precision against a reader who counts only unclear referents stays low (0.58 on 277's second reader, development).

## New sample (60 statements, seed 281, pass-1 labels only)

Drawn with `score_labels.py --draw --seed 281 --n 60 --exclude <seed-269 and seed-277 samples merged>` (397 corpus rows, 100 removed). Old is `origin/main` cdf091ac (rules 1.1), new is this branch (1.2). TP/FP/FN, precision, recall (recall only with 5 or more labelled positives).

| Rule | labelled positives | old TP/FP/FN | old precision | old recall | new TP/FP/FN | new precision | new recall |
|---|---|---|---|---|---|---|---|
| 01 vague | 8 | 7/7/1 | 0.50 | 0.88 | 8/6/0 | 0.57 (0.33 to 0.79) | 1.00 (0.68 to 1.00) |
| 02 escape | 1 | 1/0/0 | 1.00 | n/a | 1/0/0 | 1.00 | n/a |
| 03 and/or | 0 | 0/0/0 | - | - | 0/0/0 | - | - |
| 04 compound | 43 | 36/3/7 | 0.92 | 0.84 | 36/3/7 | 0.92 | 0.84 |
| 05 unit | 1 | 1/6/0 | 0.14 | n/a | 1/1/0 | 0.50 | n/a |
| 06 range | 3 | 3/0/0 | 1.00 | n/a | 3/0/0 | 1.00 | n/a |
| 07 pronoun | 22 | 22/9/0 | 0.71 | 1.00 | 22/9/0 | 0.71 (0.53 to 0.84) | 1.00 (0.85 to 1.00) |
| 08 negative | 27 | 27/0/0 | 1.00 | 1.00 | 27/0/0 | 1.00 | 1.00 |
| 09 cross-reference | 35 | 25/0/10 | 1.00 | 0.71 | 25/0/10 | 1.00 | 0.71 |

Targets as pre-registered: rule 01 recall at least 0.60 **met** (1.00); rule 01 precision at least 0.70 **not met** (0.57); rule 07 precision at least 0.85 **not met** (0.71); rule 07 recall at least 0.90 **met** (1.00); rule 05 counts only, with no flag on a brief, decision, version or PR number **met** (its two flags are "12" in "within 1 clock of 12", the one positive, and "2" in "W_OUT 2", a parameter value that the rule still reads as a quantity). Rules 02, 03, 05 and 06 have under five positives; 04, 08 and 09 were not changed.

Why the wrong flags happened (every one inspected after scoring, none used to change a rule):

- Rule 01, 6 wrong flags. On the labeller's later reading three are real vague words it missed ("wider points", "may follow", "several rejects"); three are the code's: "fast path" (a name), "would refuse" (a conditional) and "good FCS". Two of those three come from the old list, not from this change.
- Rule 07, 9 wrong flags. Five are "prove the latency rather than assume it" (the labeller did not mark the "it"); "all of them", "its stated depth", "inside it" and "it models no timing" are real pronouns it missed. This is the same sentence form as in 269 and 277, on which the two readers there also split.

## Development sets (not evidence)

The rules were built looking at these, so the numbers show what the changes do, not that they generalise. 269 labels are private (counts only here); 277 is [the first labeller](../277_req_style_recall/labels60.json) and [the second reader](../277_req_style_recall/second_reader/labels60_second_reader.json).

| Set and labels | Rule | old TP/FP/FN, precision, recall | new TP/FP/FN, precision, recall |
|---|---|---|---|
| 269, pass 1 | 01 | 7/1/2, 0.88, 0.78 | 9/1/0, 0.90, 1.00 |
| 269, pass 1 | 05 | 1/1/1, 0.50, n/a | 1/0/1, 1.00, n/a |
| 269, pass 1 | 07 | 11/9/0, 0.55, 1.00 | 11/9/0, 0.55, 1.00 |
| 269, pass 2 | 01 | 8/0/2, 1.00, 0.80 | 9/1/1, 0.90, 0.90 |
| 269, pass 2 | 07 | 20/0/0, 1.00, 1.00 | 20/0/0, 1.00, 1.00 |
| 277, first labeller | 01 | 1/3/4, 0.25, 0.20 | 5/3/0, 0.63, 1.00 |
| 277, first labeller | 05 | 0/10/1, 0.00, n/a | 0/1/1, 0.00, n/a |
| 277, first labeller | 07 | 28/8/0, 0.78, 1.00 | 28/5/0, 0.85, 1.00 |
| 277, second reader | 01 | 0/4/5, 0.00, 0.00 | 3/5/2, 0.38, 0.60 |
| 277, second reader | 05 | 1/9/8, 0.10, 0.11 | 0/1/9, 0.00, 0.00 |
| 277, second reader | 07 | 19/17/0, 0.53, 1.00 | 19/14/0, 0.58, 1.00 |

Reading: the unit rule's false alarms on the 277 sample fell from 10 and 9 to 1 (the 277 pattern of brief, decision, version and tally numbers), and the vague rule now finds what the readers marked (5 of the first reader's 5, 3 of the second reader's 5), at a price in precision against the second reader. Pronoun precision against the second reader moved only from 0.53 to 0.58: the remaining flags are pronouns with an obvious noun, which that reader did not count. The unit rule also lost recall against the second reader (1 of 9 found before, 0 now): its one true find there was one of the numbers now skipped.

## Counts over the whole corpus (397 requirements, code only)

Rows that break each rule, old code against new ([corpus_changes.json](corpus_changes.json)). A change in a count is a change in what the rule reads, not in the designs.

| Rule | old | new | gained | lost |
|---|---|---|---|---|
| 01 vague | 71 | 76 | 18 | 13 |
| 05 unit | 62 | 12 | 0 | 50 |
| 07 pronoun | 197 | 186 | 0 | 11 |

Every other rule is unchanged (02: 3, 03: 0, 04: 311, 06: 6, 08: 230, 09: 212, 10: 0). Requirements with at least one finding: 354 before, 352 now. The 50 unit findings lost are, on inspection of the lost matches, brief and decision numbers, "20 in all"-type tallies, "W up to 200"-type parameter bounds, version numbers and a few fractions ("0.95", "1.0"); 12 remain, including "59" in "MSS below 59", a true positive of the 269 labels.

## Second reader (added after merge, 2026-12-04)

A second model (Haiku 5.5) labelled the same 60 statements blind, as for 277: it saw only the statement texts and the rule sheet with no word lists ([../277_req_style_recall/second_reader/reader_instructions.md](../277_req_style_recall/second_reader/reader_instructions.md)), never the first labels, the code or its findings. Still a model, not a human.

| Rule | First reader positives | Second reader positives | Both | Agreement | Cohen's kappa | Code 1.2 against the second reader: TP / FP / FN | Code 1.1, same |
|---|---|---|---|---|---|---|---|
| 01 vague | 8 | 16 | 8 | 0.87 | 0.59 | 9 / 5 / 7 (recall 0.56, precision 0.64) | 9 / 5 / 7 |
| 04 compound | 43 | 44 | 43 | 0.98 | 0.96 | | |
| 05 no unit | 1 | 3 | 1 | 0.97 | 0.49 | 1 / 1 / 2 | 2 / 5 / 1 |
| 06 no tolerance | 3 | 3 | 3 | 1.00 | 1.00 | | |
| 07 pronoun | 22 | 31 | 21 | 0.82 | 0.64 | 30 / 1 / 1 (precision 0.97) | 30 / 1 / 1 |
| 08 negative | 27 | 28 | 27 | 0.98 | 0.97 | | |
| 09 cross-reference | 35 | 32 | 29 | 0.85 | 0.70 | 24 / 1 / 8 | 24 / 1 / 8 |

Rule 02 had one positive from each reader (the same statement); rule 03 none. Reading:
- **Pronoun:** this reader, like the first, marked pronouns broadly rather than only unclear ones, and against it the code's precision is 0.97, so most of the nine "wrong flags" against the first labels were labelling misses, as the report suggested. The "every pronoun" definition is what both readers applied; an "unclear referent only" rule would need a model judge.
- **Vague:** against this reader the rule finds 9 of 16 (recall 0.56, precision 0.64): below both pre-registered targets, and **rules 1.1 and 1.2 score the same** on this sample. The readers still disagree on what is vague (kappa 0.59), so the vague rule's figures depend on the reader.
- **Unit:** the one fresh-sample gain that holds: wrong flags 5 to 1.

Records: [second_reader/labels60_second_reader.json](second_reader/labels60_second_reader.json), [second_reader/scores_code_vs_second_reader.json](second_reader/scores_code_vs_second_reader.json).

## Records

- [PREREG.md](PREREG.md), [sample60.json](sample60.json), [labels60.json](labels60.json): the plan, the sample and the labels with their time.
- [scores_new_sample_old.json](scores_new_sample_old.json), [scores_new_sample_new.json](scores_new_sample_new.json): the evidence. `scores_dev269_p1_*`, `scores_dev269_p2_*`, `scores_dev277_r1_*`, `scores_dev277_r2_*` (each `old` and `new`): the development sets.
- [corpus_old.json](corpus_old.json), [corpus_new.json](corpus_new.json), [corpus_changes.json](corpus_changes.json): the corpus runs.
- [posthoc_label_misses.json](posthoc_label_misses.json): the post-hoc reading of the wrong flags (not evidence).
- [summary.json](summary.json): the numbers the site reads, rebuilt by [collect281.py](collect281.py).

## Known gaps and limits

- **Two targets not met** (rule 01 precision 0.57 against 0.70; rule 07 precision 0.71 against 0.85), on one labeller's labels. Pre-registered: nothing is tuned after the sample's findings are seen; nothing was.
- **The fresh sample does not test most of the new rule 01 words.** The 8 positives are "small", "large", "short", "loud", "so slow" and "as needed" cases, and the old list already caught all but "so slow". "at once", "unsafe", "stale", "loose", "handled" and the "light load" pattern are derived from, and checked only on, the development sets; "loose" and "stale" each flagged one statement that no label marked there.
- **One labeller, 60 statements, rules 02, 03, 05 and 06 with under five positives.** The labeller made 12 misses on rules 01 and 07 (listed post-hoc) while labelling quickly by the literal definition (a pronoun is "it", "its", "they", "their", "this", "these" used as a pronoun; "could" in a description is not vague). A different convention (for example not counting "its", as the 277 second reader did in several statements) would change rule 07's figures a lot.
- **Rule 07 is not "unclear referent only".** See above. The brief's example (a pronoun opening a clause with more than one candidate noun) cannot be decided without a parser, and the readers' own marks conflict on it.
- **Rule 01 remains a closed list plus two patterns.** A vague word outside them ("immediately", "properly", "as the model predicts", "the right beat") is missed; two of the second reader's five on 277 are of that kind.
- **Rule 05 still reads a bare parameter value** such as `W_OUT 2` as a quantity and misses counts the readers call unitless.
- **Corpus mix.** The 397 statements are mostly the arithmetic library's long test statements, so the figures describe that kind of text, not a user's short requirement.
- **No model judgement was scored**, the style judge's prompt did not change, and no knowledge-repository PR was made.

## Reproduce

No step below uses a model. The 269 labels are private (knowledge repository at pinned commit 57dc8ca, `benchmark_private/269_req_style_labels.json`); the others are in this repository.

```
python tools/req_style/score_labels.py --draw sample269.json                                                    # the seed-269 sample
python -c "import json; json.dump(json.load(open('sample269.json')) + json.load(open('results/277_req_style_recall/sample60.json')), open('excl.json', 'w'))"
python tools/req_style/score_labels.py --draw --seed 281 --n 60 --exclude excl.json results/281_req_style_rework/sample60.json
python tools/req_style/score_labels.py results/281_req_style_rework/labels60.json results/281_req_style_rework/sample60.json --out results/281_req_style_rework/scores_new_sample_new.json
python -m flow.req_style --corpus --json results/281_req_style_rework/corpus_new.json
python results/281_req_style_rework/collect281.py
python -m pytest -q flow/tests/test_281_req_style.py flow/tests/test_277_req_style.py flow/tests/test_269_req_style.py agent/tests/test_269_style_step.py
```

The old figures come from the same commands in a git worktree of `origin/main` cdf091ac (rules 1.1); the development scores use `--key breaks_pass2` for the 269 second pass.
