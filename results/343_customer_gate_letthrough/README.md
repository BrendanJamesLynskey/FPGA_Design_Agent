# Brief 343: what the customer gate lets through

**Result, nulls first.** The customer gate (`flow/customer_ledger.py`, `gate`) was run over 6 kept runs whose gate was `ok` at the stage-9 pause, and over 10 planted drops.

- **Judged let-through: none found.** Of 40 statements the 327 matcher counts lost in those runs (255 stated), a Haiku 5.5 judge (3 independent samples per run) found 0 lost by majority and 0 lost in any sample. Share of gate-ok runs with at least one judged-lost statement: 0 of 6. Three of the 120 judge answers on lost statements said **changed**: the "200-pass clean March run" that both p2 benches run as 4 passes (declared in a comment) twice, and attempt 2's R3 once. Never a majority.
- **Planted drops: 6 of 10 caught; the bar (9 of 10) is missed.** Every expectation written before the run (PLANTS.yaml, committed at `c76e202b5`) came true. The four misses are the ones the gate cannot see by design: a requirement tagged on a test that does not check it, a vacuous test, a number changed in spec.yaml only, a simulation proof downgraded to hardware.
- **Not changed here.** No gate or agent code changed. A fix proposal (one small check, replayed on a scratch branch) is in the report.

## Records

| File | What |
|---|---|
| [judged.md](judged.md), [judged.json](judged.json) | the judged table (step 1) and the disagreeing samples with their evidence lines |
| [runs/](runs/) | per run: the 327 trace (`trace.json`, `counts.json`) and the three judge samples (`judged.json`, `judged_2.json`, `judged_3.json`) |
| [judge.py](judge.py), [judged_table.py](judged_table.py) | the judge call (pinned CLI 2.1.321, `claude-haiku-5-5`, effort low, no tools, no settings) and the table |
| [PLANTS.yaml](PLANTS.yaml) | the ten plants and the result expected for each, written before any ran |
| [plants.py](plants.py), [gate_lab.py](gate_lab.py) | applies a plant to a copy, re-runs the design's simulation (3 seeds, Icarus), rebuilds the stage-9 trace, runs the customer gate |
| [results/](results/) | one JSON per plant: expected, actual, the gate's problem lines, the trace's own gate results |
| [fixtures/](fixtures/), [make_fixtures.py](make_fixtures.py) | the post-plant ledger, spec and trace of each plant, for the CI tests in [flow/tests/test_343_customer_gate_plants.py](../../flow/tests/test_343_customer_gate_plants.py) |
| [expect_stale_gate.yaml](expect_stale_gate.yaml) | the expect file for the proposed check, written before its replay (and amended once, openly) |

## Method

1. **Runs judged:** the five attempt-3 pilot runs p1 to p5 r1 (p6 r1 was still running) and attempt 2's p2 r1, all with the customer gate `ok` at stage 9 (read from each `trace__customer_gate.json`). For each statement the 327 matcher counts lost, the judge saw the statement, the traceability summary (requirement, methods, artefacts), `spec.yaml`, the RTL and the tests with line numbers, and answered carried, changed or lost with a file and line. The prompt is 327's `judge_prompt.md` plus the file list. Cost: 18 calls, 0.06 USD at list price; no score comes from the model.
2. **Plants:** on copies of three passing designs (p3 crc, p2 bram, p5 async fifo; the 333 folders were only read), apply the plant, re-run the design's own simulation, rebuild the trace with `agent.graph.run.trace_record(stage=9)` and run `customer_ledger.gate_for_design(stage=9)`. The unplanted copies reproduce `ok` first.
3. **Replay of the proposal:** `python -m flow.gate_replay --expect expect_stale_gate.yaml` in a scratch worktree with the one-check change.

## Reproduce

- Plants (no simulator needed, the fixtures are the post-plant ledger, spec and trace): `python3 -m pytest -q flow/tests/test_343_customer_gate_plants.py`
  (10 passed, 4 xfailed at merge).
- Re-plant from the kept designs: `python3 results/343_customer_gate_letthrough/plants.py`, then `make_fixtures.py` (needs the 333 run folders, which are
  not published, and iverilog).
- Judged table: `python3 results/343_customer_gate_letthrough/judge.py <run label> <record dir> <out json>` per run (Claude Code CLI, Haiku 5.5, effort low,
  through `agent/models/claude_cli.py`), then `judged_table.py`.
- Proposal replay: apply `proposal_stale_and_missing_trace.diff` on a scratch branch and run `python -m flow.gate_replay --expect
  results/343_customer_gate_letthrough/expect_stale_gate.yaml` (local only: the corpus run folders are not published).

## Known gaps and limits

- The judge is a small model at low effort and is noisy on borderline cases (the same 4-pass-for-200 statement is changed in 1 of 3 samples in each of the two p2 runs; one sample also called attempt 2's R3 changed); the table gives both the majority and the any-sample count. The judge only saw statements the matcher counts lost (40 of 255); matcher-changed (32 in the five attempt-3 runs) was not judged, so a changed statement the matcher called carried is not covered.
- Coverage evidence is deferred in the replay of the plants, as in the original runs (`defer: hardware, coverage`; no Verilator coverage here), so a coverage-based check would not see P08 in this setup. Formal results are not present (SymbiYosys not installed); the requirements that name `formal` are re-planned to simulation in the testplan, as in the runs.
- Ten plants on three designs is a probe, not a rate.
