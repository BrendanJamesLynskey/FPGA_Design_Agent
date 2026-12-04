# Brief 281: pre-registration (written 2026-12-04, before the sample is drawn, before any label, before any change to the rules)

Code under test (old): `flow/req_style.py` and `flow/req_style_rules.yaml` at `origin/main` cdf091ac (rules version 1.1). Rules stay advisory. Code and no-model tests only.

## Targets (on the new sample, scored against the executor's own pass-1 labels)

- REQ-STYLE-01 (vague): recall of the new code at least 0.60 **and** precision at least 0.70.
- REQ-STYLE-07 (pronoun): precision at least 0.85 **and** recall at least 0.90.
- REQ-STYLE-05 (no unit): counts only (TP/FP/FN); plus a hard condition: **no flag on a brief, decision, version, PR, issue or section number** (checked by reading every flag of the new code on the new sample).
- A rule with fewer than 5 labelled positives (or fewer than 5 flags for a precision claim) gets counts only, no rate claim.
- A target not met is reported as not met, first, in plain words. Nothing is tuned on the new sample after its findings are seen.

## The new sample

- 60 statements: `tools/req_style/score_labels.py --draw --seed 281 --n 60 --exclude <seed-269 sample + seed-277 sample, merged into one file>`, over the corpus rows sorted by (design, id). The seed-269 sample is rebuilt with the same tool (default seed); the seed-277 sample is `results/277_req_style_recall/sample60.json`.
- Labelled by the executor model (Sonnet 5.5), **not a human**, for REQ-STYLE-01 to 09 (yes/no each), using `results/277_req_style_recall/second_reader/reader_instructions.md` as the definitions (no word lists), **before any code runs on those statements**. Sample, labels and a UTC timestamp are committed and pushed before any change to the rules or code.
- The labeller is the same model family that writes the code, and has read the 277 report and both readers' labels. Not independent. The planner runs an independent second reader after hand-back; this brief does not.
- Scored: old code (main) and new code on the 60, TP/FP/FN/TN per rule, precision and recall with Wilson 95% intervals.

## Development set (never the new sample)

The seed-269 sample (labels: the private knowledge repository, pass 1) and the seed-277 sample, with **both** 277 readers' labels (`labels60.json`, `second_reader/labels60_second_reader.json`) and the misses listed in the 277 README. Reported as development, not evidence: the rules are built looking at them.

## Rule changes intended (rules version 1.1 to 1.2)

1. **01 vague.** Derive the phrases from what the readers marked on the four label sets, not from a style guide alone. Prefer patterns to bare words: an unquantified comparative or degree/size adjective or adverb on a property that could be measured (speed, size, amount, frequency, time), with no number or unit in the same clause; plus the closed words readers marked repeatedly. Weak modals ("could", "may", "should") only where they leave a requirement optional (the subject is the thing built, not a description of a user or a convention); the 277 false alarms ("a user could guess wrong") are fixtures. Every pattern is explained in `docs/requirements_style.md`.
2. **07 pronoun.** Flag a pronoun only when its referent is unclear: "it", "this", "they", "these", "those" opening a sentence or clause, or following a clause with more than one candidate noun. Never an all-caps identifier, a backticked or quoted name, a determiner ("this requirement", "these two values"), or "it" in a fixed phrase ("make it possible", "it is the case that", "it follows"). "its" followed by a noun is a possessive tied to the subject and is not flagged when the sentence has one candidate subject.
3. **05 unit.** Do not flag: brief / decision / version / PR / issue / section / clause / table numbers, ordinals ("99.9th", "3rd"), counts of things ("3 retries", "in all", "28 in all"), version-like numbers ("1.0", "14" after a product name), and a number already followed by a unit or counted noun within a few tokens.
4. Each change gets fixture tests (one hit, one clean, and each false-alarm pattern from 277's second-reader false positives).

No prompt text changes. If one looks needed it is reported, not made.

## Known threats, stated in advance

- 60 statements; most rules have few positives and wide intervals. Rule 01 may have under 10 positives, so its recall is coarse.
- One labeller who is also the author's model family; the rule definitions are read, but the labeller has seen the previous failures.
- The corpus is mostly the arithmetic library's long test statements; the sample inherits that.
- The vague-word list is built from four label sets of the same corpus, so the development numbers will be optimistic; only the new sample counts.
