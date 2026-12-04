# Report, brief 281: requirement-style rules 01 (vague), 07 (pronoun), 05 (unit), reworked against a second fresh blind sample

Headline, plain: **on a second fresh blind sample of 60 statements, scored against the executor's own pass-1 labels, two of four targets were met and two were not.** Rule 01 (vague): recall 1.00 (target 0.60, met), precision 0.57 (target 0.70, **not met**). Rule 07 (pronoun): recall 1.00 (target 0.90, met), precision 0.71 (target 0.85, **not met**). Rule 05 (unit): counts only (1 positive, 1 found, 1 wrong flag), and **no flag on a brief, decision, version or PR number** (met). The old rules (main, 1.1) already scored 0.88 recall on rule 01 here, and identical figures on rule 07, so the fresh sample mostly shows the unit-rule gain (wrong flags 6 down to 1); the vague and pronoun gains are on the development sets, which are not evidence. All 9 wrong pronoun flags and 3 of 6 wrong vague flags are, on a second look, the labeller's own misses (post-hoc, not counted). Labels are the executor model's (Sonnet 5.5), not a human's, made before any code ran on the sample. Details: results/281_req_style_rework/README.md. PR in `FPGA_Design_Agent` (branch b281-req-style), no merge.

## Done
- PREREG (3b82bb57) committed and pushed first; sample (seed 281, 60, excluding the 40 of seed 269 and the 60 of seed 277) and labels (all nine rules) committed with a timestamp (de8ce187, 2026-12-04T13:21:13Z) before any change to `flow/req_style.py`.
- Rules 1.2, built from the development sets only (269 pass 1 and 2, 277 first labeller and second reader, 277's listed misses):
  - 01: closed words from the readers' marks (at once, unsafe, stale, loose, loud, handled), a degree pattern ("so slow", "light load"), an unquantified comparative pattern ("wider points"), and no "could/might/would" inside a description (removes all four 277 false alarms).
  - 07: determiners ("this requirement"), expletive and fixed-phrase "it", and "such" are not pronouns.
  - 05: brief, decision, PR, issue, equation and version numbers, ordinals ("99.9th"), tallies ("28 in all"), fractions of full scale and parameter bounds are not quantities.
- Fixture tests: `flow/tests/test_281_req_style.py` (hit, clean and every 277 false-alarm pattern); one old 277 test updated ("this block" is now a determiner).
- Scored old (cdf091ac) and new on the new 60 (evidence) and on the four development label sets; whole-corpus rerun: rule 01 rows 71 to 76 (18 gained, 13 lost), rule 05 62 to 12 (50 lost), rule 07 197 to 186 (11 lost); every other rule unchanged.
- Docs (requirements_style.md v1.2, agent.md, README row, 277 README pointer), site (changes entry, merged_prs line, why-page sentence from the new summary.json), journal line, regenerated site.

## How verified
- `pytest flow/tests/test_281_req_style.py flow/tests/test_277_req_style.py flow/tests/test_269_req_style.py agent/tests/test_269_style_step.py` (with `FDA_PROMPTS_DIR` at a worktree of the knowledge repo at 57dc8ca): see PR for CI. `pytest site/tests` (246-sitevenv) after regenerating the site.
- Scores are produced by `tools/req_style/score_labels.py` at each commit (old in a worktree of cdf091ac); `collect281.py` rebuilds summary.json.

## What is illustrative
- Every rule-level figure on the new sample: one labeller (the code's author's model), 60 statements, rule 01 with 8 positives, rules 02, 03, 05 and 06 with under five.
- The development-set gains (rule 01 recall 0.20 to 1.00 on the 277 first labeller; 0.00 to 0.60 on the second reader; rule 05 wrong flags 10 and 9 to 1) are not evidence: the rules were built from them.
- Post-hoc counts (pronoun precision 1.00 and vague precision 0.79 if the labeller's misses are counted) are not evidence.

## Known gaps
- Two targets not met (above). Nothing was tuned after the new sample was scored.
- Rule 07 does not flag "only a genuinely unclear referent" as the brief asked: code cannot decide that and the two readers disagree on it; it flags every pronoun that stands for a noun, minus determiners, expletives and names. Pronoun precision against 277's second reader is 0.58 (development).
- Rule 01 is still a closed list plus two patterns; the fresh sample tests only its "small/large" part. "loose" and "stale" each flagged one statement no label marked (development).
- Rule 05 still reads `W_OUT 2` as a quantity and lost the one number the 277 second reader counted ("Icarus 14").
- The independent second reader on the committed statements is the planner's check; none was run here.

## Gotchas
- `99.9th` was read as the number 99 by the old regex ("99" followed by a full stop); the number pattern now refuses a following `.digit`.
- The weak-modal exemption looks back inside the clause for "that/which/who/user"; "should" and "may" are deliberately not exempt.
- Draw tool takes one `--exclude` file; the two excluded samples were merged into one file in scratch (reproduce step in the README).

## Follow-ups for the planner
1. The independent second reader on `results/281_req_style_rework/sample60.json`; it decides whether the pronoun definition (every pronoun) or an "unclear referent only" reading is wanted. If the latter, it needs a model judge (a doubtful-word style call), not code.
2. Decide whether rule 07's low-value findings ("assume it") should be advisory only at a cap or dropped from the interview's questions.
3. Rule 01 precision: "fast path", "would refuse", "good FCS" are code false alarms from the older word lists.

## Course impact
None.

## Interview note
Two lines: a closed word list found 0.20 of a reader's vague words, so the rules were rebuilt from what readers actually marked, and on a fresh sample recall passed its target while precision did not. The pre-registration is why the miss is stated as a miss: nothing was tuned after the sample's findings were seen.
