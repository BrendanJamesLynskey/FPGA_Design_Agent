# Brief 339: interview answers reach the customer ledger before the spec is finished

Code only: no agent run, no Vivado, no board. Report: [reports/339_gate_answer_timing_report.md](../../reports/339_gate_answer_timing_report.md). Code: [flow/customer_ledger.py](../../flow/customer_ledger.py), `agent/graph/run.py` (`_clarify_customer_links`, `_customer_owed_note`), `agent/graph/stages.py` (stage 0's reserved visit); tests [flow/tests/test_339_convention_answers.py](../../flow/tests/test_339_convention_answers.py) and [agent/tests/test_339_gate_answer_timing.py](../../agent/tests/test_339_gate_answer_timing.py) (committed failing first); docs: [docs/traceability.md](../../docs/traceability.md), section "When the answers reach the ledger".

## Result, nulls first

- No live run was made, so nothing here shows that the Clarifier now links the interview's answers on its own.
- The conventions rule alone would not have let 333's p2 run through: of its 32 gate problems, 3 are conventions that its final spec already carried, 9 are behavioural answers that still need a link, and 20 are test or pass problems this brief does not touch. p1: 26 problems, 18 link problems (2 conventions), 8 test or pass. p4: 49 problems, 2 link problems (no conventions), 47 test or pass.
- Brief 332's replay of 327's five runs through the new classification does not change (0 fields moved; 3 of 5 runs stopped by proxy, on the same ids).
- The order of events in the three runs: the interview's answers were known after the Clarifier's first visit and entered the ledger only at the stage-2 gate; the Clarifier's visits 2 and 3 went on compound-requirement checks.

## Records

- [replay.py](replay.py), [replay.json](replay.json): the timeline of 333's three paused runs (p1, p2, p4) from their checkpoints, their ledgers rebuilt with the new rules, what the Clarifier is shown at its first visit after the interview, the gate's problems split into link problems and test or pass problems, and 332's replay of 327's five runs again.
- The 333 records are read from `~/Claude_sandbox/_worktrees/333-rate/runs` (a paused worktree, not part of this repo).

## Known gaps and limits

- The owed lists use each run's final spec; the spec of the Clarifier's visit after the interview is not kept, so they are a lower bound.
- The convention rule is fixed patterns and can be wrong in both directions.
- The prompts are kept as hashes in the run records, so what the Clarifier's last visit was shown cannot be recovered.

## Reproduce

From the worktree root, with the repository's Python (it has LangGraph, which the checkpoints need): `python3 results/339_gate_answer_timing/replay.py` rebuilds `replay.json` (no model call). Pass another folder of 333-style run records as the first argument to replay different runs.
