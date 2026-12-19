# Brief 335 report: p6 r6 (glitch-free clock mux) run again after 334

Plain headline: **the run did not reach the stage 9 programming-approval pause (0 of 1) and stopped earlier than 331 did, at stage 3 (constraints), because the board data has no place for the transceiver reference clock the Architect declared.** 334's three fixes were not tested at stage 9; one of them (the generated-clock template in the XDC) was exercised at stage 3 and worked.

Interview note: fixing the three causes that stopped the run at stage 9 moved the stop to a different, earlier place. A run's stop point is a property of one draw as well as of the code: the Architect declared the reference clock on a port the board pack could not place, and the checks that guard constraints then contradicted each other (a clock on the port is refused; a clock on the buffer's input pin is flagged by Vivado). That is a data and rule gap, not a turn or gate-tuning problem.
How to say it: "after the stage-9 blockers were cleared, the clock mux run stopped at constraints because the board data had no transceiver reference-clock resource; n = 1, stage 9's reserve still untested live."

Executor: Sonnet 5.5, 2026-12-19 (stamps from `date`). Branch `b335-rerun` from main `10a83485c`. Results: [results/335_p6r6_rerun/README.md](../results/335_p6r6_rerun/README.md). Pre-registration committed before the run: `aef60be2e`, 2026-12-19 05:26:29 UTC (slot taken 05:26:46). Progress: `_handoff/fpga_agent/progress/335.log`.

## Done

- Pre-registered, then ran p6 r6 once through the Claude Code arm: pinned CLI 2.1.321, subscription login, 331's flags, prompts at the private checkout equal to the pin `8210e93` (manifest hash equal to the agent's pin), the whole run in one heavy slot (`peak 5.5G` declared, scope `MemoryMax=7G`, `FDA_SLOT_PREFIX=335`, text expecting about 240 minutes), posts in `confer_2026-12-07.md` before and after.
- Recorded the run, extracted per-visit results, diagnosed the stop, wrote `stage_outcomes.json` for 310, 324, 326, 331 and 335.

| Design | Run | Outcome | First failing gate | Refusals | Wall min | Weekly usage | 310 | 324 | 326 | 331 |
|---|---|---|---|---|---|---|---|---|---|---|
| p6_glitchfree_mux | 6 | stopped at stage 3 (visit limit) | stage 3 visit 1: report gate `RPT-LL-02`; last: `post_synth_methodology_no_critical` (and DRC, CDC) | 0 | 34.8 | 71 to 71 % | stopped, stage 2 and 3 limits | stopped, stage 2 limit | stopped, stage 3 | stopped, stage 9 |

Primary outcome: **0 of 1** (0 of 4 before). Secondary outcomes, each from the run's records:
- Generated-clock template written by the Constraints role: yes, accepted by `check_constraints`. `CLKMUX-SRC-GROUPED` and `CLKMUX-NO-GROUPS`: never raised (0 hits), so not shown passing. `STALE-EVID-01`: did not fire at any stage.
- Turns: clarify 7, board planning 17, design 73, constraints 105 (23, 20, 25 and 37 of 40); 202 of 360 in total; stage 9 reserve 0 used (not reached).
- Visits 0:2, 1:2, 2:1, 3:5. WNS +7.329 ns and WHS -0.033 ns are post-synthesis figures only; no implementation.
- Customer-requirements gate: applied with `--interview off` (`applies: true, ok: true`, 35 ledger entries, three hardware-only requirements listed), no extra visit.
- Wall 2087.7 s of agent time; plan-cost estimate 6.13 USD; `apiKeySource: none` on every call.
- Call hints: 13 pairs written (6 Vivado), all with `release`; **`slot_wait_s` set (0.0) on all 13 actuals lines**, including the model-started Vivado synthesis calls.
- Slot: `heavy_slot.lock`, text "335: p6_glitchfree_mux agent run 6 (Claude Code arm), 05:26, expected end +240min, peak 5.5G, Vivado impl", 05:26:46 to 06:14:22 on 19 Dec; declared 5.5G; measured largest Vivado scope peak 3861 MiB.

Approval file: **none written** (no stage 9 pause); no bitstream was built. Nothing was approved and the board was not touched.

## Diagnosis

Class: new. See the results README for the full account. In short: `architecture.yaml` declares `clk_b_ref` on the port `gt_refclk_p`; the KR260 board resource list has no MGTREFCLK entry; `check_constraints` refuses `create_clock` on that port (FDA-CON-1); the clock on the `IBUFDS_GTE4` input pin is an invalid primary clock to Vivado (TIMING-3); the port has no pin or I/O standard (NSTD-1, UCIO-1) and the buffer no LOC (AVAL-324, AVAL-326); CDC-13 (an RTL select driving a clock mux) also stayed open. The agent said so in its last message at each visit.

Recommendations (no agent change): give the board data the MGTREFCLK pair and a LOC, or let a declared `gt_refclk` clock be created on its port; catch an unplaceable reference clock at board planning; re-run p6 after that to reach stage 9.

## How it was verified

- Numbers from `results/335_p6r6_rerun/p6_glitchfree_mux/run6/` (`run_record.json`, `summary.json`, `stage_visits.json`) and the call-hint file; the build's `gates.json`, `methodology_synth.rpt` and `design.xdc` in the run directory for the failing findings. CLI version checked by `run_one.sh` before launch; usage 71 % before and after.
- Leak gate: `tools/prompts/leak_scan.py` over every tracked file, 0 hits, and `agent/tests/test_99_prompts.py` with `FDA_PROMPTS_DIR` at the pin's prompts (30 passed), both before the first push; the leak scan again before the records were pushed.
- Public-file checks (site regeneration, `pytest site/tests`, doccheck strict, test_105a, test_144, test_99) and CI: see the PR and `progress/335.log`.

## What is illustrative

One draw. That r5 got through constraints with a clock declared at a clock-buffer output, and r6 did not, is a difference of two samples; r5's architecture file was not saved.

## Known gaps

- Stage 9 reserve and the stage 9 `STALE-EVID-01` case remain untested live; the clock_mux findings were not raised.
- No implementation timing, no approval file.
- Slot expectation (240 min) was far above the run's 48 min.

## Gotchas

- `leak_scan.py` scans tracked files only: `git add` the records before scanning.
- A few `claude_code_calls.jsonl` rows carry no CLI version (text calls); the init-event calls all read 2.1.321.

## Course impact

None: no new measured fact about a design or the tools; this is an agent run.

## Follow-ups for the planner

1. Decide the MGTREFCLK gap (board pack data, FDA-CON-1 for a declared `gt_refclk`, or an earlier stage 1 check), then run p6 again.
2. Compare r5's and r6's Architect declarations if r5's draw can be recovered; the run directory is not committed.
3. The 331 README line on `slot_wait_s` null can cite 334's explanation: all 13 lines here have it set.
