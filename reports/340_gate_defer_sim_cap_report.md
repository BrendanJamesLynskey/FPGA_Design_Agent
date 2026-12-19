# Brief 340 report: the customer gate waits for evidence a later stage makes; simulate calls cannot hang for 30 minutes

Plain headline: **at stage 2 a requirement whose only missing evidence is a gate a later stage makes (a post-route timing gate, value absent, stage not run) is now deferred, not failed; replayed on 338's stopped run the customer gate goes from 3 problems to 0 at stage 2 and stays at 3 at stage 9. Every `simulate` call now stops at a 600 s cap, below the 1800 s tool limit that cost 338 about two fifths of its run, and says which test it was in, the last simulation time and that the bench may drive a clock from a 1 ps coroutine.** Not measured live: no agent run was made, so whether p6 now gets past stage 2 is open.

Interview note: a gate that reads "not yet made" as "failed" stops a run on evidence only a later stage can create; the fix is to give the evidence three states (passed, failed, not made yet) and to say at which stage "not made yet" stops being allowed. How to say it: "the customer gate failed a timing requirement at the design stage because the implementation gate it cites had not run; it now waits for that gate until stage 9, and still fails a gate that ran and is false."

Executor: Sonnet 5.5, 2026-12-19 (stamps from `date`). Branch `b340-gatedefer` from main `8c1128f6b`. Results: [results/340_gate_defer_sim_cap/README.md](../results/340_gate_defer_sim_cap/README.md). Tests committed failing first: `44d9f1dbf`. Planner change during the brief: item 4 (the knowledge entry and the pin move) was dropped to keep the PR quick to merge; the clock hint is in the simulate stop message only, and the prompts pin stays at `8210e93`.

## Done

1. **Reproduced offline** (338's run folder, read-only; the copy in the 338 worktree).
   - Each of REQ-01, REQ-03 and REQ-32 has the testplan proof entry `analysis: post_route:setup`. `trace_table` read the gates file `build/base/gates.json` (it exists at stage 2, written by the synthesis check), looked up stage `post_route`, found no value (`None`, the stage's `ran` is false) and set the result to `fail`; the method status is then `fail`, never `pending`.
   - Why `fail` and not `pending`: the deferral worked per method (`defer` lists `analysis` only when `gates.json` is absent, which at stage 2 it is not), so a `None` was a failure whichever way it came.
   - Nine against three: the customer gate was written at 12:35 from the trace of that moment (nine requirements: three citing `post_route:setup` and six citing `post_synth:post_synth_resources_in_range`); the review step re-recorded the trace and the requirements report at 12:38 from a gates file rewritten at 12:38, where the post-synth gate was true. The two files were different moments, and the stop line followed the earlier one. The value the six saw at 12:35 is not recoverable (the older gates file is overwritten); so those six are not claimed to be the same cause. The cause is the one the brief named for the three, and for the six it is the timing of two records.
2. **Gate rule.**
   - A gate of a stage that has not run (`ran` false, value absent) makes the verification `pending` with `awaiting`, and the method `awaiting`. `trace_record` takes the stage and, before stage 9, adds the token `awaiting` to the matrix's `defer`; the matrix gate and the customer gate defer such a method only while the token is there. At stage 9, or with no stage, nothing awaiting is deferred (the customer gate also drops the token at stage 9 whatever the matrix says). A gate that ran and is false, a stage that ran without the named gate, and a missing method fail as before.
   - The stop line and the gate's list: the review step now rewrites `customer_gate.json` after it re-records the trace, and the record carries the `stage` it was made at, so the saved gate, trace and requirements report agree. The stop line is built from the gate of the visit's end; it is unchanged.
   - **Tests-role choice: it may cite `post_route:setup` at stage 2.** The citation is honest evidence of a timing requirement, the self-check accepts it, and dropping it is not a way to pass (the method is then missing, a failure; both tested). Telling the role to leave `post_*` gates out would cost the requirement its evidence at stage 9.
3. **Simulate cap.** `SIM_WALL_CAP_S = 600` (override `FDA_SIM_WALL_CAP_S`, never above 1500; doubled with coverage), and a stall stop of 300 s without a new logged simulation time (only after the log has shown one). Every call runs under `flow/sim_watchdog.py` (before, only with the H2 arm), which writes `build/verif/sim_progress.json` at each heartbeat that shows a new simulation time. The result names the test, the last logged simulation time, wall time, the cap or the stall, and the hint about a 1 ps coroutine and `cocotb.clock.Clock`. Why 600 s: of 49 simulate calls in the call-hints journal (runs of 328 to 338) 42 finished in 7.5 to 96.6 s (median 38.2 s) and 7 sat for the 1800 s limit. Measured on a small bench: 20 us of simulated time takes 2.7 s with `Clock` at 6.4 ns; with a 1 ps coroutine running beside it the same bench was still going at a 60 s cap. The earlier timeout scaled with a baseline up to 7200 s, above the tool limit; it is replaced by the cap.
4. **Dropped** (planner): the knowledge entry on `Clock` against a 1 ps coroutine.
5. **Replay** ([replay.json](../results/340_gate_defer_sim_cap/replay.json)): 338 stage 2 customer gate 3 to 0 problems (end-state files; recorded 9 at 12:35), stage 9 3. The other problems of 338's last visit (`RPT-LL-02`, `STD-CLK-01`, `STD-CDC-01`) are report-gate and standards findings, not touched here. 333's three attempt-1 runs: gate result unchanged, problems 20 to 18, 32 to 25, 49 to 40. 333's restart (two runs so far, no gate record yet): unchanged. 332's five runs: unchanged.

## How it was verified

- Tests first, then code: `flow/tests/test_340_gate_defer.py`, `agent/tests/test_340_trace_record_stage.py`, `agent/tests/test_340_sim_cap.py` (14 failed before, all pass now); `agent/tests/test_42_harness.py` updated where it asserted the old uncapped call (two asserts).
- Suites named in the brief and the suites that touch these files: see the PR for the final run lists (CI at the head).

## What is illustrative

The `Clock` against 1 ps measurement is one small counter under Icarus; the ratio is a property of that bench, not a rate for a design.

## Known gaps

- n = 0 live runs: whether p6 reaches stage 3 and later is untested; 333's rate should be re-run on the new main.
- The simulation time in the stop message is the newest in the simulator's log, not live.
- The six post-synth requirements in 338's list at 12:35 were not reproduced.
- Knowledge entry (item 4) not written.

## Course impact

None. (The cocotb clock point belongs in the verification course; for the planner.)

## Gotchas

- `trace_record(design, root)` without a stage defers nothing new: only call sites that know the stage pass it (stage 2 gate, stage 9, and the review step).
- The testplan names its files relative to the repo root, so a replay of a run folder needs the copy at that path (the replay script does this and removes it).

## Follow-ups for the planner

- Knowledge entry (the dropped item 4): drive clocks with `cocotb.clock.Clock` at the real period, never from a 1 ps coroutine; measured 2.7 s against more than 60 s on the small bench.
- Re-run 333's rate on the new main (the stop at stage 2 on `post_route:setup` and the 30-minute hangs both distorted it); a p6 run is the test of the whole chain.
- Usage: 75 % at the start.
