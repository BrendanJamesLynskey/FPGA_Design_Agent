# 331: p6 r5 (glitch-free clock mux) run again after fixes 329 and 330

Question: in 326, p6 r4 stopped at stage 3 because STD-CLK-01 did not know the transceiver reference-clock buffer. Brief 329 made `IBUFDS_GTE*` a clock source for that rule, added STD-CLK-05, reserved a stage 2 visit and capped the constraints stage at 40 turns; brief 330 added the declared `gt_refclk: true` and the call-hint `release` stamp. Does p6 now get past stage 3, and where does it stop?

## Headline

- **The run did not reach the stage 9 programming-approval pause with every gate passing (0 of 1; 310, 324 and 326 were 0 of 3 for this slot). It is the first p6 run to go through stages 4 to 8: the bitstream was built, and every stage from 0 to 8 passed.** It stopped at stage 9 on the line "bring-up artefacts: BRINGUP.md does not exist".
- **326's stop did not recur.** The Architect declared `gt_refclk: true` on the reference-clock domain (`clk_b_ref`), the final RTL keeps `IBUFDS_GTE4` (no swap to a plain `IBUFDS`), and STD-CLK-01 and STD-CLK-05 both pass in the final gate output. The constraints stage used at most 38 of its 40 turns on every visit.
- **The new cause is the run's turn budget, not a gate.** The run's turn cap is 360 (6 architecture blocks, 60 per block). 343 turns were used before stage 9 (p5 r4 in 326: 174 in total; p6 r4: 227), 88 of them in the constraints stage and 90 in the design stage. The stage 9 design role then had 2 turns allowed (it used 3) and wrote nothing; visits 2, 3 and 4 had 0 turns allowed (`run_budget`), so `BRINGUP.md` and `probes.yaml` were never written and the stage 9 visit limit ended the run. A p5 stage 9 design role used 10 turns.
- A second blocker was already open at stage 8, and the agent said so: the `clock_mux` check (HDL-CLK-04, `CLKMUX-SRC-GROUPED`) and `STALE-EVID-01` were blocking, and the agent could neither write `create_generated_clock` in `design.xdc` (the build refuses it as outside the allow-list) nor change the frozen architecture. With turns left, the run would very probably have stopped there; this was not tested.
- Last base build: WNS +4.150 ns, WHS +0.018 ns, 573 LUT, 1378 FF, 0 BRAM, 0 DSP. Bitstream `p6_clk_mux_top.bit` SHA-256 `724cc96d1af82526a8785ba863f8c67ed69fbda0e073900503420e3f5b718f3e` (not committed). No stage 9 pause, so **no approval file was written**, and nothing was programmed (no board).
- n = 1: this shows that the 326 stop did not recur once, not a rate.
- Usage: 67 % before, 70 % after (shared with other sessions, whole percent). Claude Code's plan-cost estimate 9.91 USD (not a bill). Wall 212.7 min of agent time.

## Records

Pre-registration, pushed before the run: [PREREG.md](PREREG.md) (commit `9eab72ef0`, 2026-12-18 22:26:44 UTC; the slot was taken at 22:27:02). Agent: main at `ea09043bf` (includes 329 and 330). Prompts: private repository checkout whose prompts equal the pin `765de74`; manifest SHA-256 `2150175be9b009f0785642a5e45d8e4681485bfaf2aa960d4d36e42d84e7ab9c`, equal to `agent/core/prompts_pin.json`. Settings as 310, 324 and 326: `--harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code --verif-level V2 --budget-scale 3.5 --board kr260 --review off --interview off`; pinned CLI 2.1.321 (checked before launch; every call reports 2.1.321).

`p6_glitchfree_mux/run5/` holds `run_record.json` (from `record_run.py`), `stage_visits.json` (from `extract_visits.py`), `summary.json`, `model_calls.jsonl`, `claude_code_calls.jsonl`, `role_usage.jsonl`, `config.json`, `agent_stdout.log`, the trace, the verification gates, the reports of the last base build, `bringup_ready.json` and `doc.json`. [stage_outcomes.json](stage_outcomes.json) is the per-stage outcome file in 326's format with this run appended (all four briefs; 326's own file is unchanged). No bitstreams, checkpoints or design sources are committed. The agent's `architecture.yaml` was not copied by the record script this time; the `gt_refclk` reading below is from the run directory.

| Design | Run | Outcome | Stage visits | Wall min | Refusals | Plan USD | Weekly usage % | Key source | 310 | 324 | 326 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p6_glitchfree_mux | 5 | stopped at stage 9 (turn cap used up; `BRINGUP.md` missing) | 25 (0:3, 1:4, 2:4, 3:4, 4 to 8: 1 each, 9:5) | 212.7 | 0 | 9.9068 | 67 to 70 | none | stopped, stage 2 and 3 limits | stopped, stage 2 limit | stopped, stage 3 (stage 2 out of visits) |

Slot: `heavy_slot.lock`, text "331: p6_glitchfree_mux agent run 5 (Claude Code arm), 22:27, expected end +90min, peak 5G, Vivado impl", taken 2026-12-18 22:27:02 and released at the end of the run (exit 0 at 2026-12-19 02:02:48); `peak 5G` declared (the figure `vivado_peak.py p6_glitchfree_mux` gives), scope `MemoryMax=7G`. The largest Vivado call peak in the call-hint actuals was 3898 MiB. The run took 2.4 times the 90 minutes written in the slot text.

## 329 and 330 paths in this run

| Path | What the record shows |
|---|---|
| `gt_refclk: true` declared (330) | Yes: `clk_b_ref` (156.25 MHz) carries it; `clk_b` has `clock_pin: u_core/u_bufg_gt/O` |
| STD-CLK-01 | Findings in earlier visits only on a `BUFGCTRL` connected by position and on clock ports driven inside a module; in the final gate output it reads `ok`. No STD-CLK-01 finding named `IBUFDS_GTE4`. |
| STD-CLK-05 | Listed once in the trace; `ok` in the final gate output. The `ok` line does not say which path passed (board pin data or the declaration); both were available. |
| IBUFDS swap (326's stop) | Did not recur: the final RTL has `IBUFDS_GTE4 u_ibufds` |
| Reserved stage 2 visit (329) | Not needed as far as the counts show: stage 2 had 4 visits in total and at most 2 in any one entry, far from its limit; `entered_by_route` is a function, not a recorded field, so this is a reading from counts |
| Constraints stage turns (329) | Visits used 19, 31, 0 and 38 turns of 40: within the cap |
| Architecture change requests | 2: stage 3 to stage 1 (FDA-CON-19: the declared clock pins named instances that do not exist in the RTL), then stage 3 to stage 1 (an undeclared crossing from the configuration clock `usr_cclk`); both approved by the run's auto mode |
| Refused builds (314, 317) | 0 (`vivado_busy` all zero) |
| Login | `apiKeySource: none` on every init event; text calls report `oauth_token`, `firstParty`, logged in; every `model_calls.jsonl` row endpoint `claude_code`; the CLI version is 2.1.321 on every call |

## Call hints

`_handoff/fpga_agent/resources/call_hints.jsonl` did not exist before this run and now has 92 lines, 46 hint and actuals pairs, all from this run (agent SHA `9eab72ef0`, `agent_dirty` false). All 46 actuals lines carry `release` with the agent SHA; the tool string is set for Vivado 2026.1 and iverilog 12.0 and `null` for Verilator (not installed on this machine, as 330 says). 28 pairs are Vivado calls (rtl, synth, route, bitstream; one failed with exit 1 after 8 s). `slot_wait_s` is set on 18 of the 46 and on 4 of the 28 Vivado lines, all 0.0 (the slot was free at launch); on the other Vivado lines it is `null`. The lines that have it are the ones that fall inside the sampler's record of the slot; this is not explained further here.

## Stop cause

Class: new (not 310 groups A to D, not 324's "rtl: did not run", not 326's IBUFDS swap).

1. **The stages before 9 spent 343 of 360 turns.** Visits: stage 2 four, stage 3 four with two architecture change requests back to stage 1, then one visit each to stages 4 to 8; the `rtl` role used 322 turns and the `tests` role 23. Per stage: design (stage 2) 90, constraints 88, synthesis 33, implementation 32, timing 29, drc 25, board planning 32, clarify 10, power 4.
2. **Stage 9, visit 1.** The design role was allowed 2 turns, used 3 and wrote no file; the tests role used 11 and wrote `hw_checks.py` and a hardware test file. `BRINGUP.md` was not written. Gate: `bringup_ready` (`bring-up artefacts: BRINGUP.md does not exist`).
3. **Stage 9, visits 2 to 4.** 0 turns allowed, `ended: run_budget`, 0 seconds. The same gate failed each time; the fifth entry ended the run on the visit limit.
4. **What the agent said at stage 8** (its last message): the base build passes every gate; `clock_mux` (HDL-CLK-04, `CLKMUX-SRC-GROUPED`) and `STALE-EVID-01` are blocking and open; `create_generated_clock` in `design.xdc` is refused by the build ("commands outside the allow-list") and the architecture is frozen, so it called the choice the owner's or the Reviewer's.

Reading: the run turn cap, sized by blocks, was met by a design stage and a constraints stage that looped; the stage that has the fewest gates and the most paperwork (stage 9) was last in line. Evidence: `p6_glitchfree_mux/run5/summary.json` (`stop_detail`, `turn_trace`, `per_stage`, `routing_events`), `run_record.json`, `bringup_ready.json`, `agent_stdout.log` (`run_turn_cap_scaled`: 6 blocks, 360). n = 1.

## Recommendations (no agent change in this brief)

1. Hold back a fixed number of turns for stage 9 (a reserve like 329's stage 2 visit): when stage 9 is entered, its design role gets its own allowance (p5 used 10) whatever the run budget says, or the run is stopped at stage 8 with a plain line saying that the turn budget, not a gate, is what is left.
2. Let the run turn cap scale with arch change requests (each restarts stage 1) or record them separately, since two requests plus the constraints loops cost more than half of the 360 turns.
3. Decide, for p6, how a mux's generated clocks are declared when `design.xdc` may not contain `create_generated_clock`: the agent could not clear HDL-CLK-04 and would have met it at stage 9 next. The Architect can declare a created `clk_b` clock (the agent's own suggestion) or the build's allow-list can accept the command.
4. `STALE-EVID-01` after an xdc-only change in stage 8 asks for a stage 2 re-run the stage cannot trigger; either the check should not count xdc-only changes or the router should be allowed to send the run to stage 2.

## Stage outcomes for the partner project

[stage_outcomes.json](stage_outcomes.json), written by `stage_outcomes.py` from the committed records of 310, 324, 326 and 331 (same fields as [326's README](../326_p5r4_p6r4_rerun/README.md#stage-outcomes-for-the-partner-project)). The script now counts stage 9 visits for a run that reached stage 9 without pausing (326's version counted 0 for it; no earlier run was in that case, so no earlier figure changes). Across the six p6 runs: stage 2 passed in 3, stage 3 in 1 of 4 reached, stages 4 to 8 reached in 1 and passed in 1, stage 9 reached in 1 and not passed. For p5 (five runs) nothing changed.

## Known gaps and limits

- n = 1: no rate. A clean stage 9 pause would not have followed from more turns alone (the open `clock_mux` and `STALE-EVID-01` checks); this is the agent's own statement and was not tested.
- No hardware approval file exists to record: the run never reached the pause.
- The cause of which STD-CLK-05 path passed (pin data or declaration) is not in the committed records.
- The failing lines of earlier visits are read from the agents' last messages and `stage_end` events only.
- `vivado_scope_peak_gib` in `run_record.json` (1.15) is a 20 s sampler on the scope's memory file, not the builds' peak; use `vivado_last_build` and the call-hint actuals (largest 3898 MiB).
- `~/.claude/settings.json` has no `env.DISABLE_AUTOUPDATER` (as at 310, 324 and 326); the pinned copy and the arm's per-turn setting cover it.
- The leak scan (`tools/prompts/leak_scan.py`, 12 consecutive words) was run on every committed file of this directory before the first push of records: 0 hits.

## Reproduce

From a worktree of main at `ea09043bf` with the private prompts (`FDA_KNOWLEDGE` and `FDA_PROMPTS_DIR` set) and the venv `_worktrees/88-venv`:

```
results/331_p6r5_rerun/run_one.sh p6_glitchfree_mux 5
python3 results/331_p6r5_rerun/record_run.py <run dir> p6_glitchfree_mux 5
python3 results/331_p6r5_rerun/extract_visits.py <run dir> p6_glitchfree_mux 5
python3 results/331_p6r5_rerun/stage_outcomes.py
```

`run_one.sh` checks the CLI version and the weekly usage (no run at 69 % or above), takes a heavy slot, runs the agent in a memory-capped scope and samples the peak. It needs the access key file in the worktree. Model sampling differs between runs; expect other trajectories.
