# Brief 288: requirement-style checker, fewer wrong flags (rule 01 fixed terms and hypothetical modals, rule 05 parameter values)

Result first, in plain words. **Success condition met on all four label sets: fewer wrong flags on rules 01 and 05, and no true positive lost.** Rules 1.3 removed 3 of the 6 wrong rule-01 flags and the 1 wrong rule-05 flag on the seed-281 sample (first labeller), and on the held-out labels (the seed-281 second reader, scored once, at the end) 3 of the 5 wrong rule-01 flags and the 1 wrong rule-05 flag. Rule 01 precision on the held-out labels went 0.64 to 0.82 with recall unchanged (0.56, 9 of 16); rule 05 stayed counts only (3 labelled positives, 1 found; wrong flags 1 to 0). On the seed-277 sample (both readers) nothing changed, because none of the new patterns occur there. Across the whole corpus (397 requirements) the new code drops 6 flags and adds none; all 6 were read and are wrong flags (below).

The labels are models' (Sonnet 5.5 for the first labeller, Haiku 5.5 for the second reader), not a human's. **The held-out set is a held-out label set, not a held-out statement set**: the statements of the seed-281 sample were read to find the backlog cases; only the second reader's labels were unread until the end. Every rate is on at most 16 positives (rule 01) or 3 (rule 05), so a gain here is a count of wrong flags, not a rate claim.

Pre-registration: [PREREG.md](PREREG.md) (committed and pushed before any change to the checker). Code: [flow/req_style.py](../../flow/req_style.py), rules [flow/req_style_rules.yaml](../../flow/req_style_rules.yaml) (version 1.3), text [docs/requirements_style.md](../../docs/requirements_style.md), tests [flow/tests/test_288_req_style.py](../../flow/tests/test_288_req_style.py). Nothing touched a board, a model or Vivado; no prompt text changed.

## What changed (rules 1.2 to 1.3)

| Rule | Change | Backlog case it fixes |
|---|---|---|
| 01 vague | A vague word inside a fixed technical term is not read: "fast path", "slow path", "fast Fourier transform", "fast convolution", "fast retransmit", and "good" or "bad" before FCS, CRC, checksum, parity, frame or packet (a check that either matches or not; IEEE 802.3 clause 3, RFC 5681). Closed list, mirrored in the rules file. | "fast path" (B119-F-CKSUM-MODEL), "a good FCS" (B110-F-ORDER-BYTES) |
| 01 vague | "would", "could" and "might" in a contact relative clause (determiner, noun, determiner, noun, then the modal: "an order the multiply would refuse") describe a case and are not read. As the main verb ("The device would drop a frame") they still flag. | "would refuse" (B110-F-NOTIONAL) |
| 05 unit | A parameter name directly before a number is a parameter and its value, not a quantity: an identifier with an underscore ("W_OUT 2") or a one- or two-letter all-caps name ("W 8", "NB 3"). A lowercase word ("delay 2") still needs a unit. | "W_OUT 2" (FXR-F-LINT) |

## Scores (rules 01 and 05; TP/FP/FN; old is `origin/main` 4b91b79f1, rules 1.2; new is this branch, rules 1.3)

| Label set | Role | Rule | positives | old TP/FP/FN | old precision | new TP/FP/FN | new precision |
|---|---|---|---|---|---|---|---|
| 277 sample, first labeller | development | 01 | 5 | 5/3/0 | 0.63 | 5/3/0 | 0.63 |
| 277 sample, first labeller | development | 05 | 1 | 0/1/1 | 0.00 | 0/1/1 | 0.00 |
| 277 sample, second reader | development | 01 | 5 | 3/5/2 | 0.38 | 3/5/2 | 0.38 |
| 277 sample, second reader | development | 05 | 9 | 0/1/9 | 0.00 | 0/1/9 | 0.00 |
| 281 sample, first labeller | development | 01 | 8 | 8/6/0 | 0.57 | 8/3/0 | 0.73 |
| 281 sample, first labeller | development | 05 | 1 | 1/1/0 | 0.50 | 1/0/0 | 1.00 |
| 281 sample, second reader | **held-out, scored once** | 01 | 16 | 9/5/7 | 0.64 | 9/2/7 | 0.82 |
| 281 sample, second reader | **held-out, scored once** | 05 | 3 | 1/1/2 | 0.50 | 1/0/2 | 1.00 |

Recall is unchanged in every row (no true positive lost; the limit was one per rule). Recall is claimed only with 5 or more positives: rule 01 held-out 0.56 (9 of 16) before and after; rule 01 on the 277 first labeller 1.00, second reader 0.60, 281 first labeller 1.00; rule 05 counts only. The 277 rows are unchanged because neither "fast path", "good FCS", a relative-clause modal nor a parameter value occurs in their flags. The remaining wrong flags are listed under known gaps.

## Whole corpus (397 requirements, `python -m flow.req_style --corpus`)

Rule 01 rows 76 to 71, rule 05 rows 12 to 11; 6 flags lost, 0 gained. Every lost flag was read:

| Requirement | Rule | Flag lost | Verdict |
|---|---|---|---|
| FXR-F-LINT | 05 | "2" after `W_OUT` | wrong flag removed (a parameter value) |
| B110-F-NOTIONAL | 01 | "would" ("an order the multiply would refuse") | wrong flag removed |
| B110-F-ORDER-BYTES | 01 | "good" ("a good FCS") | wrong flag removed |
| B110-F-SEQ-POISON | 01 | "good" ("left with a good FCS") | wrong flag removed |
| B110-S-STRICT | 01 | "good" ("no order leaves with a good FCS") | wrong flag removed |
| B119-F-CKSUM-MODEL | 01 | "fast" ("the fast path's template-plus-fields form") | wrong flag removed |

## Records

- [PREREG.md](PREREG.md): cases, rules, scoring, held-out split and success rule, written first.
- `scores_<set>_<old|new>.json` for `dev277_r1`, `dev277_r2`, `dev281_r1` and `heldout281_r2`: counts per rule from `tools/req_style/score_labels.py`.
- `corpus_old.json`, `corpus_new.json`: the whole-corpus run at each version.
- [summary.json](summary.json): the figures above, rebuilt by [collect288.py](collect288.py) (read by the site).
- Labels and samples are those of briefs 277 and 281 (`results/277_req_style_recall/`, `results/281_req_style_rework/`); nothing new was labelled.

## Known gaps and limits

- One edit came after the held-out score: the state-word term got an exclusion ("good frame rate", "good packet size" still flag) and the compound terms got their trailing word boundary back, both found by testing near-misses, not from any held-out result. All scores and both corpus runs were re-run after it and are byte-identical to the first run, so the figures above stand.

- Wrong flags that remain, none touched by this brief (a flag the label set does not mark): rule 01 "wider" (EXP-F-EQUIV, ATN-F-EQUIV; a comparative whose comparison is in the next clause), "several" ("several rejects", both seed-281 label sets), "larger" and "loose" (277 sample), "may" ("a frame may follow", permission; first labeller only), "at once" (277 second reader only), "small" and "large" (SIN-F-EXACT, 277 second reader only); rule 05 "4" in "below 4 a quadrant" (SIN-F-LEAN-QUAD-SPLIT, 277 sample: a comparison bound read as a bare number). Some are reader disagreements as much as code errors; no rule was added for them.
- The compound-term list is closed and short (five terms and two state-word groups). A fixed term outside it flags again, and the question is wasted. The state-word rule exempts "good" or "bad" directly before a listed object, so "a good frame" is exempt even where the writer means a pleasing frame (not seen in the corpus); "a good frame rate" (a frame followed by rate, size, length, count, width, time, budget, margin, quality or throughput) still flags.
- The relative-clause rule is a word-shape test (determiner, noun, determiner, noun, modal). It will also exempt a main-verb modal after a long noun phrase of that shape ("the data the unit would"); a real main-verb "would" after a plain subject still flags (tested).
- The parameter rule reads a one- or two-letter all-caps token as a name: "MB 4" or "TX 2" before a number would be skipped although it could be a quantity. None occurs in the corpus; a unit written with the number ("4 MB") is unaffected.
- Two models labelled; neither is a human. The held-out labels belong to a statement set already read. Rule 05 has 1 to 9 positives per set: counts only.
- Not run: the seed-269 labels (private, not used), any live model run.

## Reproduce

Run every command from the repository root with the project's virtual environment. The old scores need a second checkout of commit 4b91b79f1, where the same score commands are run with the output names ending in `_old.json`; the held-out command is run once, last. No model, board or Vivado is involved.

```
R=results/288_req_style_false_flags; S=results/277_req_style_recall; T=results/281_req_style_rework
git worktree add ../old 4b91b79f1        # old code; run the score commands below in each tree, with --out ..._old.json and ..._new.json
python tools/req_style/score_labels.py $S/labels60.json $S/sample60.json --out $R/scores_dev277_r1_new.json
python tools/req_style/score_labels.py $S/second_reader/labels60_second_reader.json $S/sample60.json --out $R/scores_dev277_r2_new.json
python tools/req_style/score_labels.py $T/labels60.json $T/sample60.json --out $R/scores_dev281_r1_new.json
python tools/req_style/score_labels.py $T/second_reader/labels60_second_reader.json $T/sample60.json --out $R/scores_heldout281_r2_new.json
python -m flow.req_style --corpus --json $R/corpus_new.json
python $R/collect288.py
python -m pytest flow/tests/test_288_req_style.py flow/tests/test_281_req_style.py flow/tests/test_277_req_style.py flow/tests/test_269_req_style.py
```
