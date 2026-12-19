# Brief 331 report: p6 r5 (glitch-free clock mux) run again after 329 and 330

Plain headline: **the run did not reach the stage 9 programming-approval pause (0 of 1), but it went further than any earlier p6 run: stages 0 to 8 all passed, a bitstream was built (WNS +4.150 ns, WHS +0.018 ns), and it stopped at stage 9 because the run's turn budget was used up before the bring-up document was written.** 326's stop (the standards rule that refused the transceiver reference-clock buffer) did not recur: the Architect declared `gt_refclk: true`, the buffer stayed `IBUFDS_GTE4`, and STD-CLK-01 and STD-CLK-05 pass.

Interview note: after the reference-clock fixes (329, 330) the clock mux passed constraints, synthesis, implementation, timing, power and DRC for the first time; the stop moved from a rule that could not be satisfied to a resource that ran out (343 of 360 turns spent before the last stage). The lesson is that a turn budget sized by block count has no reserve for the paperwork stage, which has the fewest gates.
How to say it: "the clock mux now reaches a built bitstream; it stopped one stage short because the run ran out of turns, after two architecture change requests and a long constraints loop; n = 1."

Executor: Sonnet 5.5, 2026-12-18 and 19 (stamps from `date`). Branch `b331-rerun` from main `ea09043bf`. Results: [results/331_p6r5_rerun/README.md](../results/331_p6r5_rerun/README.md). Pre-registration committed before the run: `9eab72ef0`, 2026-12-18 22:26:44 UTC (slot taken 22:27:02).

## Done

- Pre-registered, then ran p6 r5 once through the Claude Code arm: pinned CLI 2.1.321, subscription login, 310's flags, prompts at the private checkout equal to the pin `765de74` (manifest hash equal to the agent's pin), inside one heavy slot for the whole run (`peak 5G` declared, scope `MemoryMax=7G`, `FDA_SLOT_PREFIX=331`), posts in `confer_2026-12-07.md` before and after.
- Recorded the run, extracted the per-visit results, ran the leak scan on every committed file before the first push of records (0 hits), diagnosed the stop, and appended the run to a new `stage_outcomes.json`.

| Design | Run | Outcome | First failing gate | Refusals | Wall min | Weekly usage | 310 | 324 | 326 |
|---|---|---|---|---|---|---|---|---|---|
| p6_glitchfree_mux | 5 | stopped at stage 9 (`run_budget`, `BRINGUP.md` missing) | stage 9, `bringup_ready`; earlier first failures: stage 3 visit 1 (architecture change request, FDA-CON-19) | 0 | 212.7 | 67 to 70 % | stopped, stage 2 and 3 limits | stopped, stage 2 limit | stopped, stage 3 |

Primary measure: **0 of 1** (0 of 3 in 310, 324 and 326). Secondary measures, each from the run's records:
- `gt_refclk: true` declared on `clk_b_ref`: yes. STD-CLK-01 and STD-CLK-05: both `ok` in the final gate output (which path of 05 passed is not recorded).
- Reserved stage 2 visit: not needed (4 visits in total, at most 2 per entry). Constraints stage: 19, 31, 0 and 38 turns of 40.
- Visits per stage: 0:3, 1:4, 2:4, 3:4, 4 to 8: 1 each, 9:5. Two architecture change requests, both approved by the auto mode.
- WNS +4.150 ns, WHS +0.018 ns, 573 LUT, 1378 FF, 0 BRAM, 0 DSP; wall 12,759 s of agent time; plan-cost estimate 9.91 USD; `apiKeySource: none` on every call.
- Call hints: 46 hint and actuals pairs written (28 Vivado), every actuals line with `release` and the agent SHA; `slot_wait_s` set (0.0) on 18 of 46 lines and on 4 of the 28 Vivado lines.
- Slot: `heavy_slot.lock`, text starting "331: p6_glitchfree_mux agent run 5", 22:27:02 on 18 Dec to 02:02:48 on 19 Dec; declared peak 5G; largest Vivado call peak 3898 MiB.

Approval file: **none written**. The run never paused at stage 9; the bitstream it built has SHA-256 `724cc96d1af82526a8785ba863f8c67ed69fbda0e073900503420e3f5b718f3e`. Nothing was approved and the board was not touched.

## How it was verified

- Every number comes from `results/331_p6r5_rerun/p6_glitchfree_mux/run5/` (`run_record.json`, `summary.json`, `stage_visits.json`, `bringup_ready.json`) written by `record_run.py` and `extract_visits.py`, and from the call-hint file for the hint lines. The CLI version was checked by `run_one.sh` before launch; usage was 67 % before and 70 % after.
- Stop cause: `summary.json` `stop_detail` (visit limit at stage 9, gate `bringup_ready`), the `turn_trace` rows for stage 9 (visit 1: rtl allowed 2, used 3; visits 2 to 4: 0 allowed, `run_budget`), `agent_stdout.log` (`run_turn_cap_scaled`: 6 blocks, 360 turns), and the agent's own last message at stage 8 for the two open blocking checks.
- `gt_refclk`, the final RTL and the gate lines were read from the run directory (`architecture.yaml`, `rtl/p6_clk_mux_core.sv`, the trace). The last base build's `gates.json` has `pass: true`.
- Leak scan: `tools/prompts/leak_scan.py` (12 words) against the pinned prompts over every file of `results/331_p6r5_rerun/` before the first push: 0 hits; a known prompt file placed beside it was caught (the scan works). The CI gate `agent/tests/test_99_prompts.py` ran with `FDA_PROMPTS_DIR` set: see the PR.
- Site regeneration, `pytest site/tests`, doccheck strict, `flow/tests/test_105a_constraint_gates.py`, `flow/tests/test_144_verified.py` and CI: see the PR and `progress/331.log`.

## What is illustrative

One draw. How the 343 turns were split (design stage 90, constraints 88, and so on) depends on the sampling; a second run could lose fewer turns to the architecture change requests. The statement that `clock_mux` and `STALE-EVID-01` would have stopped the run at stage 9 even with turns left is the agent's own, from its last message at stage 8; it was not run.

## Known gaps

- No pause, so no approval file and no test of 329's hash-bound approval on a live run.
- Which path of STD-CLK-05 passed is not in the records; the earlier visits' failing lines are read from last messages only.
- 314 and 317 (refusal waits) were not exercised (0 refusals); the reserved stage 2 visit (329) was not needed.
- `vivado_scope_peak_gib` in the run record (1.15) is a 20 s sampler, not the build peak.
- The `architecture.yaml` of the run was not copied by the record script.

## Gotchas

- `stage_outcomes.py` of 326 counted stage 9 visits only for a paused run; it would have shown this run as stopping at stage 8. The 331 copy counts stage 9 visits for a run that reached it unpaused; no earlier figure changes.
- `entered_by_route` is a function in `agent/graph/run.py`, not a field of the record, so use of the reserved stage 2 visit can only be read from visit counts.
- The slot text said "expected end +90min"; the run took 3 h 36 min. Nothing waited on the slot.

## Course impact

None: no new measured fact about a design or the tools; this is an agent run.

## Follow-ups for the planner

1. Give stage 9 its own turn reserve (or stop a run at stage 8 with a line that names the turn budget); the evidence is the stage 9 rows of the turn trace.
2. Decide how a created `clk_b` clock is declared so that `design.xdc` need not carry `create_generated_clock` (the build refuses it as outside the allow-list), or allow the command; otherwise the next p6 run will stop on `clock_mux` HDL-CLK-04.
3. `STALE-EVID-01` after an xdc-only change at stage 8 asks for a stage 2 re-run the stage cannot make; check whether it should apply to constraints-only changes.
4. A run's turn cap does not grow with architecture change requests (each restarts stage 1); the constraints stage alone used 88 turns here.
