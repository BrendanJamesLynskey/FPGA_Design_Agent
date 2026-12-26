# 326: p5 r4 (async FIFO) and p6 r4 (glitch-free clock mux) run again after fixes 314 to 325

Question: in 324 both runs stopped at stage 2 on "rtl: did not run", before any build, so the refusal, clock-object and `clock_pin` fixes (314 to 322) were never reached. Brief 325 made the harness write the RTL-stage record itself. Do the two runs now get past stage 2, and what do the fixes do when a run reaches them?

## Headline

- **One of two runs reached the stage 9 pause with every gate passing: p5 (async FIFO) yes, p6 (glitch-free clock mux) no.** Beside 310 and 324 for the same two slots: 0 of 2 each.
- **324's stop cause did not recur.** Both runs passed stage 2. In both, the model itself made no `build` call in stage 2 and the final `build/base/gates.json` holds an RTL-stage record (`rtl.ran: true`, 0 errors, 0 critical warnings), so the harness made it (325). In p5 that harness elaboration found a real error (a wrong port name on a primitive) that no earlier gate had seen; the agent fixed it on the next visit.
- **p5 r4 went from the specification to the programming-approval pause in 61 minutes**, with 4 visits to stage 2 and one visit to each later stage, no refused build (0 refusals), no architecture change request, and every stage gate true. Nothing was programmed (no board).
- **p6 r4 stopped at stage 3 after one visit, on a new cause, not 310's or 324's.** Stage 2 passed only on its sixth and last visit, and only after the agent replaced the transceiver reference-clock buffer `IBUFDS_GTE4` with a plain `IBUFDS`, because the standards rule STD-CLK-01 refuses an `IBUFDS_GTE4` output as a clock source. The constraints stage then wrote the `IBUFDS_GTE4` back (a plain `IBUFDS` cannot take the SFP reference pins on this part), which changed the files stage 2 had verified and made its checks fail again. With no stage 2 visits left the run ended with "stage 2 ... has no visits left (6 of 6 used)".
- 319's clock objects were exercised in p6: the flow named the mux output by its pin (`u_core/u_bufgctrl/O`) in the clock bounds it wrote. The 314 and 317 refusal paths and 319's "skipped beside a design group" path did not fire (0 refusals in both runs; the one design group, in each run, is the board's own `usr_cclk` against the board clock).
- n = 1 per design: this shows whether a stop cause recurs, not a rate.
- Usage: 60 % before p5, 61 % before p6, 62 % after (shared with other sessions, whole percent). Claude Code's own plan-cost estimate 6.90 and 6.89 USD (13.79 USD, not a bill).

## Records

Pre-registration, pushed before the first run: [PREREG.md](PREREG.md) (commit `aabfe66d5`, 2026-12-18 10:25:06 UTC; the first slot was taken at 10:25:23). Agent: main at `a93e54bca` (includes 325). Prompts: private repository at `a9871e5`, manifest SHA-256 equal to `agent/core/prompts_pin.json`. Settings as 310 and 324: `--harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code --verif-level V2 --budget-scale 3.5 --board kr260 --review off --interview off`; pinned CLI 2.1.321 (SHA-256 `426c3381...bbf61f`, checked before each launch; every call reports 2.1.321). One run at a time, each in slot 1 (`heavy_slot.lock`), `peak 6G` declared, scope `MemoryMax=7G`.

Per run: `<design>/run4/` holds `run_record.json` (from `record_run.py`), `stage_visits.json` (from `extract_visits.py`: every stage visit and its result), `summary.json`, `model_calls.jsonl`, `claude_code_calls.jsonl`, `role_usage.jsonl`, `config.json`, `agent_stdout.log`, the trace, the verification gates, the reports of the last base build and the agent's `architecture.yaml`. [summary.json](summary.json) holds the two-run table; [stage_outcomes.json](stage_outcomes.json) the per-stage outcomes (below). No bitstreams, checkpoints or design sources are committed; the p5 bitstream (`p5_async_fifo_soak.bit`) has SHA-256 `3f0bce6a9a24ef9925fd972ad2d24d9567d6c63183e1d2ae996211b12f5c290e`.

| Design | Run | Outcome | Stage visits | Wall min | Refusals | Plan USD | Weekly usage % | Key source | 310 outcome (same slot) | 324 outcome |
|---|---|---|---|---|---|---|---|---|---|---|
| p5_async_fifo | 4 | stage 9 pause, every gate passing | 15 (0:3, 1:2, 2:4, 3 to 8: 1 each) | 61.0 | 0 | 6.8968 | 60 to 61 | none | stopped, stage 3 limit (15 refusals) | stopped, stage 2 limit |
| p6_glitchfree_mux | 4 | stopped at stage 3, stage 2 out of visits | 11 (0:2, 1:2, 2:6, 3:1) | 62.0 | 0 | 6.8933 | 61 to 62 | none | stopped, stage 2 limit (6 refusals) | stopped, stage 2 limit |

Primary measure (stage 9 pause with every gate passing): **1 of 2**. p5 r4: the final `build/base/gates.json` has `pass: true`, `gates_last` has all nine stage entries true, the stop is "paused: awaiting the owner's approval to program the board (stage 9)". Last base build: WNS +2.555 ns, 337 LUT, 1412 FF, 0.5 BRAM tile, 0 DSP. Slots held: p5 10:25 to 11:29 UTC, p6 11:31 to 12:51 UTC on 18 Dec; no overlap.

## What 325 did in each run

| | p5 r4 | p6 r4 |
|---|---|---|
| Model `build` calls in stage 2 | 0 (builds by stage: constraints 3, timing 1) | 0 (constraints 3) |
| RTL-stage record at the end of stage 2 | `rtl.ran: true`, 0 errors, 0 critical warnings, 3 warnings (the harness's elaboration; `build/base/stages.txt` has `rtl_reports`) | same, 0 errors, 0 critical warnings, 3 warnings |
| Did the harness's elaboration find something? | Yes, at the end of visit 3: `Synth 8-11365`, port `DATARVALID` does not exist on `USR_ACCESSE2` (the agent read it in `build/base/vivado.log`); fixed in visit 4, which passed | Not as a stop; stage 2 stopped on STD-CLK-01 (a standards rule) in visits 1 to 5 |
| Stage 2 | passed at visit 4 of 6 | passed at visit 6 of 6 |
| Constraints left to stage 3 (325's side effect) | Yes: stage 2 passed with `design.xdc` still to be written; stage 3 passed in one visit | Yes: stage 2 passed; stage 3 failed in one visit (see below) |

The reading that the harness made the record comes from the trace (no `build` tool call by the model in stage 2) and the final `gates.json`; the traces do not print "ensure_rtl_record".

## Fix paths (per run, from the run's records)

| Path | p5 r4 | p6 r4 |
|---|---|---|
| Refusal waits, refused build not a visit (314, 317) | Not exercised: 0 refusals, `vivado_busy` all zero | Same |
| `clock_pin` / `clock_muxes` declarations (319, 322) | None declared: both clocks are ports (`clk_c3`, `gt_refclk_p`) | `clock_pin: u_bufg_b/O` on `clk_b`, `u_bufgctrl/O` on `mux_clk`, and a `clock_muxes` entry (`run4/architecture.yaml`), as in 324 |
| Flow clock-object naming (319) | Not needed (port clocks) | Fired: the flow's bounds name the mux output `[get_clocks -of_objects [get_pins {u_core/u_bufgctrl/O}]]` (`build/base/known_post.xdc`); 3 clock pairs refused for want of a declared crossing, 1 skipped as related, by the flow's own rules |
| Flow bound skipped beside a design clock group (319) | Not exercised: 1 bound written, 0 skipped; the design's one group is the board's `usr_cclk` against the board clock | Not exercised, same |
| Architecture change request and approval (309, 319 budget) | None (no `ARCH_CHANGE_REQUEST`, no `arch_change` event) | None |
| FDA-CON-19 (322 rule list), generate-block pin names (325) | Not triggered (no `clock_pin`) | Not triggered (no generate block) |
| Login on every call | `apiKeySource: none` on every init event; text calls report `oauth_token`, `firstParty`, logged in; every `model_calls.jsonl` row endpoint `claude_code` | Same |

## Stop cause of p6 r4

Class: new (not 310 groups A to D, not 324's "rtl: did not run").

1. **Stage 2, visits 1 to 5.** The Designer wrote a design with the reference clock entering through `IBUFDS_GTE4` into a `BUFG_GT` (the transceiver reference pair on the SFP, which a plain input buffer cannot take on this part), and a `BUFGCTRL` mux. Lint and simulation passed; STD-CLK-01 reported two findings: `BUFGCTRL` "connected by position" (cleared in visit 2 by putting the instance on one line), and the `BUFG_GT` input "a derived clock". The agent tried a wrapper module, `ODIV2` instead of `O`, a moved buffer, and wrote a waiver proposal that no gate reads. The reading from the code is that the rule's source list is the cause: `flow/standards_check.py` `CLOCK_PRIMS` names `IBUFDS?`, `IBUF`, `BUFG...`, `MMCM...` and `PLL...`, and not `IBUFDS_GTE4`, so the one buffer that can receive this clock is not a clock source for the rule.
2. **Stage 2, visit 6.** The agent changed the top to a plain `IBUFDS`; STD-CLK-01 passed and stage 2 passed. Its last message says the change may not place or route on the board and asks the owner to confirm.
3. **Stage 3, one visit.** The constraints role (31 of 30 turns used; its last message is "I'll build again") rewrote `rtl/p6_clkmux_top.sv` back to `IBUFDS_GTE4` (its `ODIV2` output feeding the `BUFG_GT`) and `rtl/xilinx_sim_stubs.sv` (trace seq 45, 48 and 54 of stage 3; its messages say it swapped the reference buffer to `IBUFDS_GTE4` and then built; why is not stated beyond that). The stage then failed; the router sent the cause back to stage 2, which had used 6 of 6 visits, with the line "snapshot verification: the files stage 2 verified changed since its last passing gate (rtl/p6_clkmux_top.sv, rtl/xilinx_sim_stubs.sv); stage 2's checks on the current files fail: lint not passing" (and STD-CLK-01 on the second line). Event `route_refused_no_visits`.

Reading: a standards rule that cannot be satisfied with the only legal clock input, a stage-2 pass bought by an unsafe RTL change, and a visit budget spent on the rule are three parts of one cause. Evidence: `summary.json` (`stop_detail`, `turn_trace`, `routing_events`), the agents' last messages (`claude_code/` in the run directory, not committed), the trace calls `write_file rtl/p6_clkmux_top.sv`, seq 45 and 54 of stage 3, `flow/standards_check.py` line 150. n = 1.

## Stage outcomes for the partner project

[stage_outcomes.json](stage_outcomes.json), written by `stage_outcomes.py` from the committed records of 310, 324 and 326 (`run_record.json`, `summary.json`, and `stage_visits.json` where it exists, which is 326 only). Plain counts. Fields:

- `runs[]`: one entry per run: `design`, `brief`, `run` (brief and record directory), `outcome`, `highest_stage_reached` (0 to 9; stage 9 counts when the run paused at the programming approval), `stages` (keys "0" to "9", stage names in `stage_names`).
- Per stage: `visits` (stage visits, from the record; stage 9 is 1 when the run reached the pause); `passed`: `true` or `false` (the stage's entry in `gates_last`: whether its gates passed at its last visit), `"not reached"`, or `"paused at the programming approval"` (stage 9: everything but the board gates is checked, the board gates are not run); `visit_results` (a list of "pass" or "fail" per visit, 326 runs only, from `stage_end` events of the trace); stage 2 also has `lint_pass`, `sim_pass`, `elaboration_pass` and `basis` (all true when stage 2 passed; otherwise a gate is false only when a failing line of the last visit names it, so these are lower bounds on what passed), and stage 4 has `synth_pass` (equal to its `passed`).
- `totals[design][brief]` and `totals[design]["all"]`: per stage `runs_reached`, `visits`, `runs_passed` and `runs_paused_at_programming_approval`.

Across the five runs of each design (310: 3, 324: 1, 326: 1): p5 reached stage 9 in 3 (310 r1, r2 and 326 r4), stage 3 in 4, passed stage 2 in 4; p6 reached stage 3 in 3 and passed stage 2 in 2 of 5, never reaching stage 4. These are counts of single draws.

## Known gaps and limits

- n = 1 per design: no rate, no significance. p5 passing once, with 310 p5 r1 and r2 also passing, says the family is within reach, not how often.
- The 314, 317 and the 319 skip path were not exercised (no refusal and no design clock group between the design's own clocks); 319's mux clock objects were, in p6, up to the failed constraints stage. No synthesis, implementation, timing or power result exists for p6.
- The harness-record reading (above) rests on the trace and `gates.json`, not on a log line.
- The first failing gate per stage-2 visit is read from the agents' last messages and `stage_end` events; the failing lines of earlier visits are not stored in the committed records.
- `vivado_scope_peak_gib` in the run records (about 1.2 GiB) comes from a 20 s sampler on the scope's `memory.peak` and is not the build's peak; the builds' own `run.json` values are in `vivado_last_build` (scope peak 4201 MiB for p5, 3738 MiB for p6; each run's builds were 378 s and 236 s).
- `~/.claude/settings.json` has no `env.DISABLE_AUTOUPDATER` (as at 310 and 324); not edited. The pinned copy and the arm's per-turn setting cover it.
- Wall times are agent wall time; the runs did not overlap each other.

## Reproduce

From a worktree of main at `a93e54bca` with the private prompts at `a9871e5` (`FDA_KNOWLEDGE` and `FDA_PROMPTS_DIR` set to it) and the venv `_worktrees/88-venv`:

```
export PATH=<pinned 2.1.321 bin>:$PATH FDA_KNOWLEDGE=<knowledge checkout at a9871e5>
results/326_p5r4_p6r4_rerun/run_one.sh p5_async_fifo 4
results/326_p5r4_p6r4_rerun/run_one.sh p6_glitchfree_mux 4
python3 results/326_p5r4_p6r4_rerun/record_run.py <run dir> <design> 4
python3 results/326_p5r4_p6r4_rerun/extract_visits.py <run dir> <design> 4
python3 results/326_p5r4_p6r4_rerun/stage_outcomes.py
```

`run_one.sh` checks the CLI version and the weekly usage (no run at 66 % or above), takes a heavy slot, runs the agent in a memory-capped scope and samples the peak. It needs the access key file in the worktree. Model sampling differs between runs; expect other trajectories.
