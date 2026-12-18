# Brief 332: every customer requirement reaches the spec and a test, or the run says so

Code and prompts only: no agent run, no Vivado, no board. Report: [reports/332_customer_requirements_gate_report.md](../../reports/332_customer_requirements_gate_report.md). Code: [flow/customer_ledger.py](../../flow/customer_ledger.py); tests [flow/tests/test_332_customer_gate.py](../../flow/tests/test_332_customer_gate.py) (committed failing first) and [agent/tests/test_332_customer_gate_in_the_run.py](../../agent/tests/test_332_customer_gate_in_the_run.py); docs: [docs/traceability.md](../../docs/traceability.md), section "Customer requirements".

## Result, nulls first

- No live run was made, so nothing here shows that the Clarifier fills the `from` links or what the gate costs in visits.
- Replay of brief 327's five runs through the ledger, offline. Literal (those runs have no `from` field): every requirement entry (167) is unlinked. Proxy (an entry is linked when 327's matcher found it at the spec stage): the link check would stop 3 of 5 runs, on 4 statements. A further 36 statements were lost or changed only after the spec; the gate's test and pass checks would have to catch them, and the kept records hold no test results to replay that.
- Judged column over 327's 52 non-carried statements (one Sonnet call per run): of the 25 the matcher called lost, 16 were judged carried (a matcher miss), 5 changed, 4 lost; of the 27 it called changed, 11 carried, 12 changed, 4 lost. A separate column: no 327 count uses it.

## Records

- [replay.py](replay.py), [replay.json](replay.json): the replay. [judge.sh](judge.sh), [judge.py](judge.py), [judged.json](judged.json), [judged_calls.json](judged_calls.json): the judged column, per-call cost and usage from the CLI's own report (the first call pays for the CLI's cached context).
- The verdicts are merged into the five `trace.json` files and `counts.json` (`totals.judged`) of [results/327_requirement_trace](../327_requirement_trace/README.md); 327's own counts are unchanged.

## Known gaps and limits

- The proxy for "linked" is 327's matcher, which is coarse; the judged column shows about half of its non-carried statements were misses.
- The judged verdicts are a model's reading of the evidence lines 327 kept, not a score.
- The ledger's kinds come from fixed rules, so a context statement can be gated and a requirement can escape.

## Reproduce

From the worktree root, with the repository's Python: run `python3 results/332_requirements_gate/replay.py` to rebuild `replay.json` (no model call, it reads the committed 327 run folders). `results/332_requirements_gate/judge.sh <raw folder>` then `python3 results/332_requirements_gate/judge.py merge <raw folder>` and `python3 results/332_requirements_gate/judge.py fold` make the judged column again with one Sonnet call per run through the pinned Claude Code CLI on the Max plan and rewrites `judged.json` and `judged_calls.json`; it needs that CLI and costs about two dollars of plan-equivalent. The tests are `python3 -m pytest flow/tests/test_332_customer_gate.py agent/tests/test_332_customer_gate_in_the_run.py` with the prompts directory set as `agent/core/prompts.py` describes.
