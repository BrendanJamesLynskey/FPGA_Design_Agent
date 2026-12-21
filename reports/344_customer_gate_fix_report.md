# Brief 344 report: the customer gate fails stale requirements and a missing trace at stage 9 (FF-c fix)

Plain headline: **the customer gate now catches 8 of the 10 planted drops (it caught 6), and the replay over every kept run moved exactly one line, as predicted.** The two it still misses (a tag on a test that does not check the requirement, a vacuous test) need a different kind of check.

Goal link: "Verified against the customer's requirements" row (planted drops caught: 6 of 10 to 8 of 10, bar at least 8, met) and the "good example" row (FF-c fix, measured before and after). Executor: Sonnet 5.5, 2026-12-21. Branch `b344-gatefix` from main `1fb44f600`. No live agent run, no model call, no Vivado, no heavy slot; the 333 folders were only read. Progress file `_handoff/fpga_agent/progress/344.log`. Results: [results/344_gate_fix/](../results/344_gate_fix/README.md).

## Done

| Step | Result |
|---|---|
| Expect file first | [expect.yaml](../results/344_gate_fix/expect.yaml), committed before any change to `flow/`: one predicted change (`333a1_p4_fir_dsp_r1/2.2`, `n_fails` and `customer_problems`) |
| Tests first | P04 and P06 moved out of `xfail` into the "caught" list; new tests: stale requirement with no customer link is not a customer problem, a missing trace at stage 9 fails, a missing trace at stage None, 0, 2 and 8 stays a note. Commit with `4 failed, 14 passed, 2 xfailed` |
| Change | `gate()` in `flow/customer_ledger.py`: a linked requirement in `trace.change.stale` is a problem; with a ledger and no trace at stage 9 or later, a problem. Docstring and the customer-gate section of `docs/traceability.md` updated |
| Plants | **8 of 10 caught** (before: 6). P04 and P06 caught; P03 and P08 stay `xfail(strict)`. The three unplanted designs pass. `pytest flow/tests/test_343_customer_gate_plants.py`: 18 passed, 2 xfailed |
| Replay | `python -m flow.gate_replay --expect results/344_gate_fix/expect.yaml`: exit 0, 160 events, 1 change against baseline, predicted; 0 unpredicted, 0 predicted that did not happen. Log: [replay.log](../results/344_gate_fix/replay.log) |
| Baseline | `results/gate_replay/baseline.json` re-recorded; a replay now shows 0 changes against it |

| | Before (343) | After |
|---|---|---|
| Planted drops caught | 6 of 10 | 8 of 10 (bar 8) |
| Unplanted designs passing | 3 of 3 | 3 of 3 |
| Replay verdict flips | n/a | 0 |
| Replay lines changed | n/a | 1 (predicted) |

Error texts: `customer requirement CUST-nn (REQ-nn): the requirement changed since the baseline but its tests and proofs did not; re-run the evidence for REQ-nn, or restore the text the customer agreed` and `no traceability record at stage 9, so the test and pass checks did not run: re-run the stage-9 trace (see the trace_record error in the run log) and fix what stopped it`.

## How it was verified

- Tests: `python3 -m pytest -q flow/tests` (full suite; result in the PR). Plants file: 18 passed, 2 xfailed.
- Replay: the command above, with the repository's `.venv` (`langgraph` is needed; without it every run reports a replay error and the tool exits 3).
- `python3 flow/doccheck.py --check`: 0 problems. `leak_scan` and the name check are in the PR description.

## What is illustrative

- Ten plants on three designs are a probe of the gate's logic, not a rate. Eight of ten is the count for these plants.
- The replay covers kept runs only; no live run was made, so the effect on a real run's repair loop (a stale requirement now routes a stage back) is not measured.

## Known gaps

- P03 and P08 stay open: a per-requirement "can this test fail" check (mutation scoring on linked simulation requirements) is its own brief.
- The stale check only sees a requirement that differs from an earlier trace record's baseline.
- The stale check applies at every stage the gate runs with a trace, not only stages 2 and 9, as 343's diff did; the replay (all stage visits) shows the one line it moves.
- The planned `docs/status.md` row and the site changes-list entry were not made: see follow-ups.

## Gotchas

- `python -m flow.gate_replay` needs `FPGA_Design_Agent/.venv/bin/python`; a worktree has no `.venv` of its own.
- The ledger file is `_handoff/fpga_agent/reports/agent_improvement_ledger.md`, not in the repository.

## Follow-ups for the planner

1. `docs/status.md` does not exist on main `1fb44f600` (brief 345 creates it, branch `b345-readme`); I did not create a competing file. Row for 344 once 345 merges: "| 344 | The customer gate fails a customer-linked requirement the trace lists as stale and a missing traceability record at stage 9: planted drops caught 6 to 8 of 10, replay 1 predicted line changed, 0 flips ([report](../reports/344_customer_gate_fix_report.md)) | PR open |".
2. The site's changes list needs a merged PR in `site/changes/merged_prs.json`, and 343 (#476, #479) has no entry either; add the 343 and 344 entries after merge (the contract refuses an unmerged PR number).
3. The per-requirement "can this test fail" brief for P03 and P08.
4. 333's later runs: add with `results/gate_replay/build_corpus.py` at 333's end, as planned.

## What the process taught us

- Writing the expect file from 343's two files before touching `flow/` made the replay a plain yes or no: the one changed line was already named, so there was nothing to interpret.
- A gate that returns ok with a note when its own evidence failed to build is the same bug as a test that passes when it did not run; the cheapest fix is to fail at the stage where the evidence must exist, and keep the note before it.
- A fresh worktree has no `.venv`: the replay's "replay error" per run is easy to misread as a corpus problem. Exit 3 with 0 events replayed is the sign.

## Know-how candidates (status `uncurated`, not merged)

1. Statement: "The customer gate now fails a customer-linked requirement whose text or proof list changed since the baseline while its evidence did not; the fix is to re-run the evidence or restore the agreed text." Provenance: this report, plants P04 and P06, `results/344_gate_fix/`. Confidence: measured (2 of 2 plants, fixtures). Applies: stages 2 and 9, any design with an interview ledger.
2. Statement: "Gate-ok still does not mean a tagged test checks the requirement; P03 and P08 are open." Provenance: 343 and this report. Confidence: measured (2 of 2 missed). Retire when a "can this test fail" check lands.

## Course impact

none.

## Family matrix

Not applicable: no device-family behaviour measured.

## Ledger line (also in `_handoff/fpga_agent/reports/agent_improvement_ledger.md`)

KEPT. Both bars met (plants 8 of 10; replay 0 unpredicted). Could the check detect it: yes for the planted classes (stale text or proof, missing trace); no for a test that does not check its requirement.

## How to explain this in an interview

I measured a gate by planting ten faults, found it missed four, then wrote the two-line fix for the two it could see, wrote the expected verdict changes down first, and checked them against every kept run: exactly one line moved, the one I predicted.
