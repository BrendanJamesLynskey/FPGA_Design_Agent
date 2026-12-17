# 324: the two pilot runs that stopped in 310 (p5 r3 async FIFO, p6 r3 glitch-free clock mux), run again after fixes 314 to 322

Question: in 310, p5 r3 and p6 r3 stopped with builds refused by the machine-wide Vivado limit, and were never re-run. Since then the flow reports a refused build as refused and not as a stage visit (314, 317), no longer writes bounds that a design clock group overrides, gives clock muxes clock objects (319), and the Architect has been told about `clock_pin` (322). Does the 310 stop cause recur?

## Headline

- **Neither run reached the stage 9 pause: 0 of 2 (310 for the same two slots: 0 of 2).** Both stopped at the stage 2 visit limit on the same gate line, "rtl: did not run", before any Vivado build.
- **The 310 stop cause did not recur, because neither run got far enough to meet it.** Refused builds: 0 in both runs. Neither run reached the constraints stage, so the 314, 317 and 319 paths were not exercised at all (no build, no exception check, no flow-written clock group). The refusal fix is neither confirmed nor refuted by these two runs.
- **A different cause stopped both: stage 2 ended without the flow's RTL-stage record.** `build/base/gates.json` has `rtl: {ran: false}` in both runs. The flow marks that stage as run only when an elaboration report (`methodology_rtl.rpt`) exists, which needs a build. Both agents' last messages say they had not run the full check or a build, and the memory-capped scope peaked at 1.2 GiB, with no build reports in either run directory. The failing line carries a reason since 317 ("the rtl stage is in the gates record but not marked as run") but says nothing about what to do. 310's p4 r3 stopped the same way, so this line has now ended 3 of 11 runs on these specs (n is small).
- **The 322 passage did make the Architect declare `clock_pin`** (p5: `clk_rd`, p6: `clk_b` and `clk_mux`, plus a `clock_muxes` entry in p6). In p5 this led to a loop: the generate block `u_clk_rd_buf` was not accepted by FDA-CON-19, the wrapper module that would satisfy it failed STD-CLK-01 (clock driven by a sub-module), and the last move left `architecture.yaml` naming a path that no longer exists in the RTL.
- n = 1 per design: this shows whether one stop cause recurs, not a rate.
- Usage: weekly reading 50 % before p5 r3, 51 % before p6 r3, 52 % after (shared with other sessions, whole percent). Claude Code's own cost estimate: 7.09 and 6.21 USD (13.30 USD, not a bill).

## Records

Pre-registration, pushed before the first run: [PREREG.md](PREREG.md) (commit `92bebf226`, 2026-12-17 10:04 UTC). Agent: main at `7600e1a1b`. Prompts pin `4ae9ed6be24962b63a4351730e9e1ab88b304618` (310 used `57dc8ca0...`; the new pin holds 322's Architect passage). Settings as 310: `--harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code --verif-level V2 --budget-scale 3.5 --board kr260 --review off --interview off`; pinned CLI 2.1.321 (SHA-256 `426c3381...bbf61f`, checked before each launch; every call reports 2.1.321). One run at a time, each in a heavy slot (slot 2, `peak 6G` declared, scope `MemoryMax=7G`).

Per run: `<design>/run3/` holds `run_record.json` (from `record_run.py`), `summary.json`, `model_calls.jsonl`, `claude_code_calls.jsonl`, `role_usage.jsonl`, `config.json`, `agent_stdout.log`, the trace, the verification gates and the agent's `architecture.yaml`. [summary.json](summary.json) holds the two-run table. No bitstreams, checkpoints or design sources (no build was made).

| Design | Run | Outcome | First failing gate | Stage visits | Wall min | Vivado busy refusals | Plan USD | Weekly usage % | Key source | 310 outcome (same slot) |
|---|---|---|---|---|---|---|---|---|---|---|
| p5_async_fifo | 3 | stopped: stage 2 visited more than 6 times | rtl: did not run (stage 2, 6 visits in a row) | 13 (0:4, 1:2, 2:7) | 39 | 0 | 7.0931 | 50 to 51 | none | stopped, stage 3 limit (15 refusals) |
| p6_glitchfree_mux | 3 | stopped: stage 2 visited more than 6 times | rtl: did not run (stage 2, same failure on 3 consecutive visits) | 12 (0:2, 1:3, 2:7) | 26 | 0 | 6.2081 | 51 to 52 | none | stopped, stage 2 limit (6 refusals) |

Primary measure (reaches stage 9 with every gate passing): **0 of 2**. Slots held: p5 r3 10:06 to 10:54 UTC and p6 r3 10:55 to 11:25 UTC on 17 Dec (agent start to exit); no overlap.

## Fix paths (per run, from the run's records)

| Path | p5 r3 | p6 r3 |
|---|---|---|
| Refusal waits, refused build not a visit (314, 317) | Not exercised: 0 refusals, `vivado_busy` all zero, no build made | Same |
| `clock_pin` / `clock_object` / `clock_muxes` declared (319, 322) | `clock_pin: u_clk_rd_buf/u_bufg_gt/O` on `clk_rd` (`run3/architecture.yaml`); no mux | `clock_pin` on `clk_b` and `clk_mux`, and a `clock_muxes` entry (`run3/architecture.yaml`); the agent changed the entry's `instance` to `u_bufgctrl` itself to clear STD-CLK-01 (a file meant to be frozen; no change request) |
| Flow bounds skipped beside a design clock group (319) | Not exercised (no constraints stage reached) | Same |
| Architecture change request and approval (309, 319 budget) | None (0 `arch_change` events) | None; the run returned once to stage 1 (stage visits 1:3) |
| FDA-CON-19 (322 rule list) | Fired: the agent's last messages name it | Not named |
| Login on every call | `apiKeySource: none` on every init event; text calls report `oauth_token`, `firstParty`, logged in; every `model_calls.jsonl` row endpoint `claude_code` | Same |

## Stop causes

Both: stage 2 visit limit (the mechanism), gate "rtl: did not run" (the failing line), no build. Class: other (not output limit, not infrastructure, not constraints, not refusals).

### p5 r3 (39 min wall)
The visits went through test-bench faults first (the tests role found `test_slow_read_full` comparing against a model snapshot taken after the one it needed, and `test_counter_wrap` expecting more stalls than the spec's slow-read rate allows), then FDA-CON-19: the declared clock pin `u_clk_rd_buf/u_bufg_gt/O` named a generate block, not an instance. Wrapping the buffers in a module `clk_rd_buf` made FDA-CON-19 pass and STD-CLK-01 fail; moving them back into the top passed STD-CLK-01 and left `architecture.yaml` naming a path that no longer exists (the agent says so and notes the file is frozen). No visit ran a build or the full check: the last four rtl messages say so ("I did not run `check` or `gates`", "I haven't run a build or the simulation"). Stage 2 ended after 6 visits with the gate line unchanged.

### p6 r3 (26 min wall)
STD-CLK-01 (clock mux not declared) was cleared by the agent editing the `instance` name in `architecture.yaml`; the simulation then failed on a bench fault (clocks started in the first test and cancelled when it ended, by the agent's reading), and a later `simulate` passed; the stage gate still said "rtl: did not run". The last visits tried constraints before any build existed: a `create_clock` and a `create_generated_clock` in `design.xdc` (the second refused by the constraint allow-list, so removed) because "the flow found no Vivado clock named `clk_b`". The last message says `check_constraints` was never run and that a build is needed.

Reading: in both runs the agent worked on lint, standards and the simulation, finished its turns with DONE, and stage 2 never ran the Vivado elaboration that fills the RTL-stage record. Whether the agent is expected to start that build, or the harness should, is the question for the planner (recommendations in the report). This reading comes from `flow/gates.py` (`stages["rtl"]` is set from `methodology_rtl.rpt`), each run's `build/base/gates.json`, the Vivado scope peaks and the agents' last messages; it is not a replay.

## Known gaps and limits

- n = 1 per design: no rate. A clean run would have shown 310's stop cause absent once; these two show nothing about it, because neither reached it.
- No build was made, so no number about timing, resources, CDC or the clock fixes exists from these runs.
- The reading of why stage 2 never produced the RTL-stage record is from the code and the agents' own messages; the traces do not state it.
- `~/.claude/settings.json` has no `env.DISABLE_AUTOUPDATER` (as at 310); not edited. The pinned copy and the arm's per-turn environment cover it.
- The first launch of p5 r3 (10:05) exited at once with "access key required" (the worktree had no `.env`; copied from the main checkout as the house rules say, never printed); no agent call was made, no record exists, and the run was launched again at 10:06.
- Wall times are agent wall time; the runs did not overlap each other.

## Reproduce

From a worktree of main at `7600e1a1b` with the private prompts at the pinned knowledge commit and the venv `_worktrees/88-venv`:

```
export PATH=<pinned 2.1.321 bin>:$PATH FDA_KNOWLEDGE=<knowledge checkout at 4ae9ed6>
results/324_p5r3_p6r3_rerun/run_one.sh p5_async_fifo 3
results/324_p5r3_p6r3_rerun/run_one.sh p6_glitchfree_mux 3
python3 results/324_p5r3_p6r3_rerun/record_run.py <run dir> <design> 3
```

`run_one.sh` checks the CLI version and the weekly usage (no run at 56 % or above), takes a heavy slot, runs the agent in a memory-capped scope and reads the peak. It needs the access key file in the worktree. Model sampling differs between runs; expect other trajectories.
