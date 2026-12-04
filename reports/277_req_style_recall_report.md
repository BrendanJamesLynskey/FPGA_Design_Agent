# Report, brief 277: requirement-style rules, known misses and false alarms, fresh blind sample

Headline, plain: **on a fresh blind sample of 60 statements, the negatives target was met (recall 1.00, was 0.53; target 0.85) and the vague-word target was not (recall 0.20, was 0.00; target 0.70), and REQ-STYLE-01 (precision 0.25) and REQ-STYLE-07 (0.78) are below the 0.90 precision floor.** REQ-STYLE-05 (one labelled positive, ten wrong flags) is counts only. Labels are the executor model's (Sonnet 5.5), not a human's, made before the old or new code was run on the sample; the labeller had read the 269 report. Details: results/277_req_style_recall/README.md. PR #406 (branch b277-req-style), no merge.

## Done
- PREREG committed and pushed (3fe358cf) before anything else; fresh sample (seed 277, 60, excluding the 40 of seed 269; draw tool gained `--seed --n --exclude`) and labels committed with timestamp 2026-12-04T07:19:08Z (bd805cd2) before any change to flow/req_style.py.
- Rules 1.1: negatives extended ("no X", nothing, none, not + verb; numeric bounds excluded); closed size-word list `VAGUE_SIZE` (14 words, in code and rules file, equality tested); all-caps names not pronouns; "rather than" and preposition "about" not vague; list-setting numbers not quantities. Fixture tests (hit and clean) in flow/tests/test_277_req_style.py. Code only: no prompt change, no KB PR.
- Scored old and new on fresh 60 (pass 1 only) and on the 269 development set (labelled as such); whole-corpus rerun with changed counts (negative rows 125 to 230; vague 72 to 71 with 30 gained and 31 lost; unit 65 to 62; pronoun 201 to 197; others unchanged).
- Docs (requirements_style.md v1.1, agent.md, README rows, 269 README pointer), site (changes entry, merged_prs line, why-page sentence read from the new summary.json), journal line, regenerated site.

## How verified
- `pytest flow/tests/test_277_req_style.py flow/tests/test_269_req_style.py agent/tests/test_269_style_step.py`: pass. `pytest site/tests` (246-sitevenv): 188 passed, 2 skipped. A wider agent test run showed 7 failures in agent/tests/test_68_document_resume.py, all "prompt manifest not found" (the prompt directory was not available in this worktree; unrelated to these files); CI is the gate.

## What is illustrative
- All the rule-level figures: one labeller, 60 statements; rules 02, 03 have no positive, 05 and 06 one and two, vague five.
- The development-set gains (vague 0.33 to 0.78, negatives 0.52 to 1.00) are not evidence: the rules were written from that set's misses.

## Known gaps
- Four of five fresh vague positives ("at once", "unsafe", "handled", "light") are outside the short closed list; widening was not done after seeing the sample.
- REQ-STYLE-01 FPs are the modal "could"; REQ-STYLE-05 FPs are brief, decision, version and "in all" numbers; REQ-STYLE-07: "this requirement" and labeller misses ("its stated depth").
- The planner's blind re-label by another reader is still the check.

## Gotchas
- Running the whole `flow/tests` starts cocotb simulations (minutes); I stopped it and ran the relevant files only.
- `is not` (old list) swallowed "is not less than"; fixed with a bound look-ahead.

## Follow-ups for the planner
1. A brief to decide the vague list (add "light", "immediately", "handled"?) against a second fresh sample; and to add brief/decision/version numbers and "in all" to rule 05 skips; "this requirement" and weak modals in descriptive clauses.
2. Second reader for the fresh labels.

## Course impact
None.
