# Brief 344: the customer gate fails stale requirements and a missing trace at stage 9

**Result, nulls first.** Two small changes to `gate()` in `flow/customer_ledger.py`, taken from brief 343's proposal, checked on the ten planted drops and replayed over every kept run.

- **Planted drops: 8 of 10 caught (was 6 of 10); the bar (at least 8) is met.** P04 (a number changed in `spec.yaml` only) and P06 (a simulation proof downgraded to hardware only) are now caught. P03 (a tag on a test that does not check the requirement) and P08 (a vacuous test) are still missed, by design: they need a per-requirement check that a test can fail, a separate brief. The three unplanted designs still pass.
- **Replay: 0 unpredicted changes, 0 predicted changes that did not happen** (exit 0). One kept verdict line changes, as predicted in [expect.yaml](expect.yaml) before any change to `flow/`: the failed attempt-1 stage-2 visit `333a1_p4_fir_dsp_r1/2.2` gains one customer-gate problem (40 to 41 problems, 44 to 45 failures) and fails on the same first gate. No verdict flips. The missing-trace change moves nothing (every kept run that reaches stage 9 has a trace).
- `results/gate_replay/baseline.json` is re-recorded in the same pull request.

## Records

| File | What |
|---|---|
| [expect.yaml](expect.yaml) | the predicted verdict changes, committed before any change to `flow/` |
| [replay.log](replay.log) | `python -m flow.gate_replay --expect results/344_gate_fix/expect.yaml` over the 14 kept runs (160 events), exit 0 |

## Method

1. Expect file written and committed first. 2. Tests first: P04 and P06 moved from `xfail` to "caught", two new tests for the stage-9 missing trace and its pre-stage-9 counterpart (4 failing at that commit). 3. The change: a customer-linked requirement listed in the trace's `change.stale` is a problem; at stage 9 a missing traceability record is a problem (before stage 9 it stays a note). 4. Plants and replay re-run.

## Reproduce

- `python3 -m pytest -q flow/tests/test_343_customer_gate_plants.py` (18 passed, 2 xfailed).
- `.venv/bin/python -m flow.gate_replay --expect results/344_gate_fix/expect.yaml` (local only: the corpus run folders are not published). Needs the repository's `.venv` (the replay imports `langgraph`).

## Known gaps and limits

- P03 and P08 are not caught. The stale check also cannot see a requirement worded wrongly in the first trace record (no baseline to differ from).
- The replay cannot show the effect on a live run; no live run was made. The replay output cuts problem lists, so which requirement is stale on the one changed visit is not listed.
