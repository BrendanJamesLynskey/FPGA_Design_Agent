# Brief 324 report: p5 r3 and p6 r3 run again after fixes 314 to 322

Plain headline: **neither run reached the stage 9 pause (0 of 2, as in 310), and neither met 310's stop cause: no build was refused, because neither run made a build.** Both stopped at the stage 2 visit limit on the line "rtl: did not run", the same line that ended 310's p4 r3. The refusal and clock fixes (314, 317, 319) were not exercised, so these two runs neither confirm nor refute them.

Interview note: a fix is only tested when a run reaches the code it changed; these two runs stopped one stage earlier, on a gate that needs a Vivado elaboration nobody started, so the next improvement is to make that step impossible to miss.
How to say it: "two reruns of the stopped pilots: both stopped earlier than before, at the design stage, because the flow's RTL record needs a build the agent never started; the clock and refusal fixes were not reached; n = 1 each."

Executor: Sonnet 5.5, 2026-12-17 (stamps from `date`). Branch `b324-rerun` from main `7600e1a1b`. Results: [results/324_p5r3_p6r3_rerun/README.md](../results/324_p5r3_p6r3_rerun/README.md). Pre-registration committed before the first run: `92bebf226`, 2026-12-17 10:04 UTC.

## Done

- Pre-registered, then ran p5 r3 and p6 r3 one at a time through the Claude Code arm (pinned CLI 2.1.321, subscription login, 310's flags, prompts pin `4ae9ed6`), each in a heavy slot (slot 2, peak 6G declared, posts in `confer_2026-12-07.md` before and after).
- Diagnosed both stops from the run summaries, last agent messages and `gates.json`.

| Design | Run | 324 outcome | First failing gate | Vivado refusals | Wall min | Weekly usage | 310 outcome (same slot) |
|---|---|---|---|---|---|---|---|
| p5_async_fifo | 3 | stopped, stage 2 limit (7 visits) | rtl: did not run | 0 | 39 | 50 to 51 % | stopped, stage 3 limit (15 refusals) |
| p6_glitchfree_mux | 3 | stopped, stage 2 limit (7 visits) | rtl: did not run | 0 | 26 | 51 to 52 % | stopped, stage 2 limit (6 refusals) |

Primary measure (stage 9 with every gate passing): **0 of 2**. **Fix paths fired:** refusal waits 0 (no refusal); `clock_pin` declared in both (p5 one, p6 two plus a `clock_muxes` entry); flow bounds beside a design group not reached; architecture change request none; FDA-CON-19 fired in p5. **Login source:** `apiKeySource: none` on every init event of both runs; text calls logged in by `oauth_token`; every model call endpoint `claude_code`.

## How it was verified

- Every number comes from `results/324_p5r3_p6r3_rerun/<design>/run3/` (`run_record.json`, `summary.json`) written by `record_run.py`; the CLI version was checked by `run_one.sh` before each launch; usage was read before and after each run (50, 51, 52 %).
- `FDA_PROMPTS_DIR=<pinned prompts> FDA_PROMPTS_UNPINNED=1 python -m pytest agent/tests/test_99_prompts.py`: 30 passed before the records were pushed.
- Site regeneration, `pytest site/tests`, doccheck strict, `flow/tests/test_105a_constraint_gates.py`, `flow/tests/test_144_verified.py`, lint and CI: see the PR and `progress/324.log`.

## What is illustrative

Two single draws. The reading that stage 2 never ran the Vivado elaboration comes from `flow/gates.py` (the `rtl` stage is marked run only when `methodology_rtl.rpt` exists), the `rtl: {ran: false}` entry in each `build/base/gates.json`, the scope memory peaks (1.16 and 1.25 GiB) and the agents' own last messages; no trace states it. The p5 FDA-CON-19 and STD-CLK-01 loop is read from the agent's messages.

## Known gaps

- No build, so no timing, resource, CDC or constraint result from these runs; the 314/317/319 fixes still lack a live exercise (319's replay table remains the only evidence).
- n = 1 per design.
- The first p5 r3 launch failed before any agent call because the worktree had no access key file (copied per the house rules); no record exists for it.
- `DISABLE_AUTOUPDATER` is still absent from `~/.claude/settings.json` (as at 310).

## Gotchas

- A worktree that runs the agent needs the access key copy (`cp ~/Claude_sandbox/FPGA_Design_Agent/.env <worktree>/.env`); `run_one.sh` does not check for it and the launch exits with code 2 and "access key required" within a second.
- "rtl: did not run" now says why (317), but not what to run. In p5 and p6 the agent read it as a clock problem and went on editing constraints and architecture files.
- Slot 2 was used because a partner project held slot 1; no waiting was needed.

## Follow-ups for the planner (recommendations only; the agent was not changed)

1. **Say what produces the RTL-stage record, in the failing line and in the stage 2 repair prompt** ("run the build tool at the rtl stage; lint, simulate and check do not fill this record"), or have the harness run the elaboration itself when the agent ends a stage 2 visit with lint, standards and simulation passing. Three of the last eleven runs on these specs ended on this line (310 p4 r3, 324 p5 r3, p6 r3).
2. **Reach the code the earlier fixes changed.** Re-run p5 and p6 once the line above is fixed (or run them from a state where a stage 2 build already exists), since 314, 317 and 319 are still unexercised in a live run.
3. **A declared `clock_pin` inside a generate block.** In p5 FDA-CON-19 asked for an instance path and STD-CLK-01 rejected the wrapper module that would provide one. Decide which rule wins for a BUFG_GT in a labelled generate block (322 did this for muxes: `g_mux[i].u_mux/O`) and tell the Architect the accepted spelling.
4. **A stage 2 agent changing `architecture.yaml` by hand** (p6 changed a `clock_muxes` instance; p5 left a `clock_pin` naming a vanished path) should go through the change request path of 309 and 319, not edit the frozen file; check whether the file is writable at stage 2.

## Course impact

None (no new measured fact about the device or the flow; the stop is an agent-flow behaviour).
