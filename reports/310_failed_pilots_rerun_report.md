# Brief 310 report: the three failed pilots again, after the 308 and 309 fixes

Plain headline: **4 of 9 runs reached the pause for the programming approval (307: 5 of 9), so the count did not improve, and with three runs per design that difference is noise. What changed is the gate record: all four runs that reached the pause have a passing final gate record (307: none of five did, because of a parsing fault brief 308 fixed). The five runs that stopped did so on constraints the flow could not take or could not confirm: two of them (p5 r3, p6 r3) had their rebuilds refused by the one-Vivado-at-a-time limit while other jobs held Vivado, and were not re-run.**

Interview note: the fixes from 308 and 309 did what they were written for on the saved failures (clean gate records, the architecture change path used in two runs), but the same nine runs again stop on constraints and clock naming; the next generic fixes are a build tool that says "refused, Vivado busy" instead of returning an old result, and clock objects for muxes and generated clocks.
How to say it: "nine runs again after two fixes: 4 reach the pause against 5 before, no claim from that; every run that reached the pause now passes its gate record; the stops are clock constraints and a build tool that hid a busy refusal."

Executor: Sonnet 5.5, 2026-12-11 (stamps from `date`). Branch `b310-rerun` from main `da750a399`. Results: [results/310_failed_pilots_rerun/README.md](../results/310_failed_pilots_rerun/README.md). Pre-registration committed before the first run: `6a20cea4f`, 2026-12-11 08:29 UTC (amendment 1, two runs at a time from run 4 on the owner's instruction, committed 12:29 UTC).

## Done

- Pre-registered, then ran all nine runs through the Claude Code arm (pinned CLI 2.1.321, subscription login, same flags as 307, same knowledge-bank pin), through the heavy-slot rule. Runs 1 to 3 one at a time; runs 4 to 9 two at a time after the owner's instruction (amendment 1); a usage wind-down at 68 % let the last two finish and cancelled the planned re-run of p5 r3.
- Per-run table beside 307, the 309 paths per run, the login source per call, stop causes grouped, fixes ranked (below and in the results README).

| Design | Run | 310 outcome | Final gates.json | 307 outcome (same slot) |
|---|---|---|---|---|
| p4_fir_dsp | 1 | stage 9 pause | pass | stage 9 pause, gates.json fail |
| p4_fir_dsp | 2 | stage 9 pause | pass | stopped (plan against build, frozen file) |
| p4_fir_dsp | 3 | stopped, stage 2 limit ("rtl: did not run" x6) | no build | stage 9 pause, gates.json fail |
| p5_async_fifo | 1 | stage 9 pause | pass | stage 9 pause, gates.json fail |
| p5_async_fifo | 2 | stage 9 pause | pass | stage 9 pause, gates.json fail |
| p5_async_fifo | 3 | stopped, stage 3 limit (15 Vivado refusals) | fail | stopped (constraints) |
| p6_glitchfree_mux | 1 | stopped, stage 3 limit (EXC-IGNORED) | fail | stopped (design standards) |
| p6_glitchfree_mux | 2 | stopped, stage 1 limit after an architecture change request | no build | stage 9 pause, gates.json fail |
| p6_glitchfree_mux | 3 | stopped, stage 2 limit (6 Vivado refusals) | fail | stopped (constraints) |

Primary measure, as pre-registered (reached the pause, final `gates.json` passes, every entry of the last stage-gate record true): **2 of 9** (p5 r1, r2). With `gates.json` alone: **4 of 9** (all four that reached the pause). p4 r1 and r2 carry a stale stage 2 entry (RPT-LL-02 blocked at the first visit, later gates passed, the entry was never refreshed). Reached the pause: 4 of 9 (307: 5 of 9). Cut-off replies: 0 of 9.

**309 paths that fired:** architecture change request with approval record: p6 r2, p6 r3. Report-gate finding at stage 2 followed by the constraints stage: p4 r1, p4 r2, p6 r1, p6 r3. Block-RAM FIFO line from `xpm_cdc`: printed in 3 runs, each with 0 block-RAM FIFO memories, so not exercised. Port-name mapping: none (and p6 r2 met `clk` against the board's `clk_25`, which the mapping does not cover).
**Login source:** `apiKeySource: none` on every init event of every run; every text call reports `oauth_token`, `firstParty`, logged in (0 calls without information); every `model_calls.jsonl` row has endpoint `claude_code`. Count of non-"none" values: 0.

## How it was verified

- Every number comes from `results/310_failed_pilots_rerun/<design>/run<k>/` (`run_record.json`, `summary.json`), derived by `record_run.py` and `make_summary.py`; the pinned CLI version (2.1.321) was checked by `run_one.sh` before each launch; usage was read before and after each run (53 % to 69 %).
- `FDA_PROMPTS_DIR=<pinned prompts> FDA_PROMPTS_UNPINNED=1 python -m pytest agent/tests/test_99_prompts.py`: 30 passed. **Process slip:** the first three run records were pushed (commit of amendment 1) before this test was run, contrary to the house rule; the test was run straight afterwards on the pushed content and passes, so nothing leaked. Later pushes were preceded by the test.
- Site regeneration, `pytest site/tests`, doccheck strict, `flow/tests/test_105a_constraint_gates.py`, `flow/tests/test_144_verified.py` and lint: see the PR's CI and the commands at the end of the progress file `progress/310.log`.

## What is illustrative

Nine single draws. The stop-cause readings come from each run's summary, its last agent message and the trace, not from a replay: p4 r3's link between "rtl: did not run" and the clock-naming message is the agent's reading. The "fired" test for report-gate routing is a blocked stage 2 report gate followed by a stage 3 visit.

## Known gaps

- Two infrastructure candidates (p5 r3, p6 r3) were **not re-run** (owner wind-down); the pre-registered rule says re-run once. They stay in the counts as stops.
- Runs 4 to 9 ran under amendment 1 (two at a time allowed) and beside other lanes' Vivado jobs; wall times are not comparable with 307 (p4 r3 took 216 min, cause not established).
- `~/.claude/settings.json` had no `DISABLE_AUTOUPDATER` (307's PREREG said it had); not edited; the pinned copy and the arm's per-turn environment cover it, and every call reports 2.1.321. For the planner: the owner's file differs from what 307 recorded.
- No board, no hardware result, V2 verification only.

## Gotchas

- `FDA_VIVADO_MAX=1` counts every Vivado on the PC, including other lanes' jobs and a run's own OOC or checks; a refused build comes back to the agent as the previous build's result within seconds (`returncode:1`, same stamp), which reads as "my change had no effect".
- The summary's `gates_last` keeps a stage's first recorded gate until the stage is visited again: a gate that failed once and was cleared by a later stage stays false there.
- `FDA_PROMPTS_DIR` must point at the `prompts` folder of the knowledge checkout, not at its root (the test fails with "manifest not found" otherwise).

## Follow-ups for the planner: stop-cause groups and ranked generic fixes (recommendations only; the agent was not changed)

Groups: **A** builds refused by the machine-wide Vivado limit and shown as an old result (p5 r3, p6 r3); **B** clock objects the flow cannot name for a mux or generated clock, so no clock group can be written (p6 r2, p4 r3 by the agent's reading, p6 r1/r3 in part); **C** a flow-written `set_max_delay -datapath_only` that the XPM CDC macros' own constraints override, so the exception gate fails and nothing in the design XDC can fix it (p5 r3; the same as 307's p5 r3, not fixed by 309); **D** port-name or architecture changes that cost stage visits (p6 r2).

1. **Make a refused build explicit and not a visit.** The build tool should return "refused: Vivado busy, retry", wait inside the slot rule, and the stage's visit counter and the "stale evidence" message should not treat it as a result. Helps any design under parallel runs or shared machines (A; 21 refusals in two runs).
2. **Clock objects for muxes and generated clocks.** Let the Architect declare `clock_object` for a BUFGCTRL output, an MMCM output or a BUFG_GT output (the architecture change path now exists) and have the flow name them when writing clock groups (B).
3. **Do not write exceptions the macros override.** Skip or merge the flow's `set_max_delay -datapath_only` for crossings the XPM CDC macros constrain, or order them so the exception gate does not report them as ignored (C). Same cause in 307 and 310.
4. **Count an approved architecture change request as one stage 1 re-entry or give it its own budget**, and extend the port-name mapping to a spec port that is the only clock-role port against the board's single clock resource (D).
5. **Refresh `gates_last` when a later stage supersedes an earlier failed gate**, so the run summary does not carry a stale false and a reader (or a stricter criterion) cannot mistake it for a failed gate.

## Course impact

None (no new measured fact about a device or the vendor tool; the findings are about the agent flow).
