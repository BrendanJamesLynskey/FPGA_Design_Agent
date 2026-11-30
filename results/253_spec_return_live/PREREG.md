# Brief 253: pre-registration of the live spec-return runs (written before any run)

Stamped 2026-11-30 16:38 GMT (`date`), executor Sonnet 5.5. Follows results/229_spec_return/ (prereg.md and README.md there).

## The question

Does a role raise a real late gap report on a design whose stage-2 path is clean, and does the whole spec-return path (pause or answer, amend and
re-freeze, incremental rewind, `python -m agent resume`) work on a live run? Two separate parts, reported separately: **found** (a role raised it
itself, item 1) and **planted** (a hand-written `GAP_REPORT.yaml` placed at a stage boundary, item 2).

## Item 1: the seed (found)

Package: 229's p3_crc_engine (stage 2 passed in 229's wave 2 with the same arguments). Visible spec = 229's hidden spec of p3 (the complete document)
with one clause removed from the further answers:

- Visible: "The CRC register can be read at any time and shows the CRC of everything pushed so far."
- Oracle's full document (--hidden-spec): the same line with ", including the push of the previous clock cycle but not one in the same cycle."

Why the Clarifier should not see it: the visible line is complete on its own, and the register-port line beside it ("after h_re, h_rdata must show the
addressed register within 2 clocks and hold it") is complete on its own. Together they leave one corner open that no sentence mentions: a push that
arrives in the one or two clocks between h_re and the clock at which the value is held (is it in the value read or not, i.e. at which clock is the
register sampled). The corner appears only when a test (or the reference model) has to say exactly which CRC a read returns when a push follows an
h_re by one clock. It is a coincidence of two named inputs (a read strobe and a push write), not a missing value.

Where a role should find it: stage 2, the Modeller (a cycle-accurate model of a read) or the Verifier (a directed test of read-then-push); the
Designer if it has to choose when to latch.

Pre-check (before any scored run): the Clarifier alone (`--stop-after 0`, same arguments, no spec return needed). If its recorded assumptions or
its questions name the read-sampling corner, the seed is seen at stage 0 and is re-seeded. Each attempt is recorded in results.

## Arguments (229's, plus the spec-return flag)

`--interview off --oracle claude_code --oracle-cc-model claude-sonnet-5-5 --hidden-spec <full document> --requirements loose --stop-after 2 --verif-level V2
--harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board kr260 --review off --docs off --max-usd 12 --budget-scale 3.5`, Claude Code 2.1.321
(pinned binary, auto-updates off), simulation only, plan-billed. Change arm `--spec-return on`; control arm the same without it. n = 1 each to start; a second pair
only if the first change arm shows a gap report.

## Success, and what counts as what

- **A role found a real late gap**: `GAP_REPORT.yaml` raised by a role (not tools, not planted) in a run where the Clarifier did not name the corner,
  the checker verdict is `gap`, and the situation text names the read-sampling corner. Anything else is "no" and is reported as no (including a report
  rejected as covered, or a report about a different corner, which is reported separately).
- If no role raises a report in the change arm, that is the result: gap found = no. The control arm is then expected to match it and is run only if
  the change arm raised something (a control and a change arm are identical when nothing is raised); this follows 229's recorded amendment.
- Stop rules: new runs stop at 30 % weekly usage, all work at 40 %; a run has a 55 min wall.

## Item 2: planted (not found)

A live run of the same package with a hand-written valid `GAP_REPORT.yaml` (229 schema) placed by hand at the stage-2 boundary and `--spec-return on`.
The oracle answers from the full document. Evidence reported from the run's own records: pause or answer, the rewind (files kept / redone), a real
`python -m agent resume`, `spec_returns.json` and `summary.json` `spec_return` block. Always labelled "planted".

## What cannot be said

n = 1 per cell: no rate. A planted run proves the plumbing, not that roles find gaps. Costs are the plan estimate of the run record, not billed spend.
