# 333: success-rate baseline (a fixed set, repeated runs): pre-registration (third attempt, on the post-340 main)

Third attempt. The second attempt (draft PR #472, branch `b333-rate2`, 6 pilot runs, code before 340/341) is superseded by this one and closed with a link once this PR is open; its records are kept unchanged under [attempt2_pre340/](attempt2_pre340/) as "attempt 2, pre-340 code" and are **not** part of this set (different code). The owner's SW0 decision ("Remap to another switch") is in the benchmark amendment of 2026-12-19 ([benchmark/AMENDMENTS.md](../../benchmark/AMENDMENTS.md)), merged into this branch, so all 16 development tasks run. Written from `date` at commit time, before the first scored run. Method of [331](../331_p6r5_rerun/PREREG.md), [335](../335_p6r6_rerun/PREREG.md), [326](../326_p5r4_p6r4_rerun/README.md) and [327](../327_requirement_trace/PREREG.md) where this file is silent. The set is in [SET.md](SET.md), frozen by this commit. Changes against attempt 2: code (340 gate-defer/sim-cap and 341 are in), the queue order, the usage limits, the two-lane pacing; everything else is the same.

## Question

How often does a request become a bitstream that is verified against what the customer asked for? This round sets the baseline; every later round of fixes is measured by re-running this same set. The agent is not changed during the set.

## Primary outcome (per run, 0 or 1)

The run **reaches the stage 9 programming-approval pause with every gate passing, including 332's customer-requirements gate**. Read exactly as in 331, plus the customer gate:
- the run's stop is the stage 9 pause ("paused: awaiting the owner's approval to program ...");
- the final `build/base/gates.json` has `pass: true`;
- every entry of `gates_last` in the run summary is true;
- `build/trace/customer_gate.json` is not `ok: false`.

For the **benchmark development tasks** there is a second, independent condition, the grader pass: every hidden acceptance test passes on the run's final `rtl/` (`benchmark/tools/run_task.py`, Icarus 12.0, run by the recorder, never by a model), the post-route timing is met (WNS and WHS at least 0) and a bitstream was built. The benchmark rate counts a run only when **both** hold; the two parts are reported separately as well. A pilot has no independent hidden test, so its primary outcome is the one above only.

## Secondary outcomes (per run)

1. Customer statements carried, changed and lost: 327's matcher (`tools/requirement_trace/trace.py`) over the request and each oracle answer, plus the 332 ledger (entries, kinds), the `customer_reqs` gate outcome, and the visits it added (read from `customer_gate.json`, the routing events and the stage visits). For a benchmark task the "not elicited" column is not computed (no hidden spec file in 327's format; an empty file is passed). 327's own caveat holds: its counts over-count "changed", so they are coarse.
2. The first failing stage visit, the failing gates at the end, and the stage reached.
3. WNS and WHS (post-route timing summary where a build reached it).
4. Wall time (agent wall seconds; two runs may share the machine, see Pace).
5. Usage: the weekly reading (whole percent, shared with other sessions) before and after each run, and Claude Code's plan-cost estimate summed over the run's calls (not a bill).
6. `apiKeySource` on every init event (expected `none`), model-call endpoints (expected `claude_code`), CLI version, Vivado scope peak.

A stop is classified by hand after reading the run (first failing gate, what the agent tried, why it did not converge): **old** (named in 310, 324, 326, 331, 335) or **new**, and **grouped** in the report by cause. A failure outside the agent (CLI, token, tool server, slot, machine) is infrastructure: recorded, re-run once, and a second one is NOT RUN with evidence. No run is repeated or dropped for a better result.

## Settings (the same for every run)

- Command, pilots: `python -m agent run pilots/209/<id>/spec.md --name <id>_r<k> --board kr260 --review off --interview oracle --hidden-spec results/227_requirements_readiness/pilot_hidden_specs/<id>.md --requirements loose --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code`.
- Command, benchmark: the same with `benchmark/tasks/<id>/spec.md`, `--board nexys_a7_100t` and `--hidden-spec benchmark/tasks/<id>/hidden/spec.yaml`. Neither run to a stage cap: each runs to the stage 9 pause or to a stop.
- **`--requirements loose`, and why.** 327 found that `standard` stops p1 at stage 0 (five high-risk questions the oracle cannot answer, because it may only quote the hidden spec, and `standard` does not let a default stand for them); `loose` is the agent's own default for a run with `--hidden-spec`, and every earlier benchmark run used it. So the rate here is a rate under `loose`, with the model oracle as customer. It says nothing about `standard` or `strict`, or about real customers.
- The customer is simulated (the model oracle, Haiku, `--oracle-cc-model` at its default, quoting only the hidden spec). Roles run on claude-sonnet-5-5; effort at the arm's default; subscription only, no `ANTHROPIC_API_KEY`.
- Agent code: commit `ad5cce61e07a6713299175afc17395889b601f41` (`R333_COMMIT`) = main `42e2c33fb` (which includes 339, 340 and 341) merged with the SW0 benchmark amendment `809f669f4` (`benchmark/` files only); no agent code differs from main. Worktree `_worktrees/333-rate3` (branch `b333-rate3`). **Every run, including any after a resume, uses this commit even if main moves.** Only files under `results/333_rate_baseline/` are added to the branch before the end of the set.
- Prompts: the private knowledge repository, read only, never moved, at `_worktrees/kb-prompts-pin` (HEAD `2c915fd`); `agent/core/prompts_pin.json` names `8210e93` and `git diff 8210e93 HEAD -- prompts` there is empty; `prompts/MANIFEST.json` has SHA-256 `f5c0fb672ea3819e96b2cffd46c9ee64fb5fd4634a189cb9aecc83d39d492d77`, equal to `manifest_sha256` in `agent/core/prompts_pin.json`. `FDA_KNOWLEDGE` and `FDA_PROMPTS_DIR` point at it.
- Claude Code CLI: the pinned copy of 2.1.321 at `_worktrees/307-evalbin/bin/claude` (a real file), SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`, first on PATH; version checked before every launch (mismatch = PREFLIGHT_FAIL, no record, stop flag). `~/.claude/settings.json` has no `env.DISABLE_AUTOUPDATER` and the executor does not edit it (as at 331 and 335): the pinned copy and the arm's per-turn `DISABLE_AUTOUPDATER=1` cover auto-update. No `apt`, `pip` or Docker pulls.
- Other tools: Vivado 2026.1 (flow default), Verilator 5.048 (`~/.local/opt/verilator-5048`), Icarus 12.0, Python 3.12.3, venv `_worktrees/88-venv`.
- The set: [SET.md](SET.md); queue order [queue.txt](queue.txt). Scripts: `run_one.sh` (one run), `driver.sh` (a lane), `record_run.py` (the record and the grader), all committed with this file.

## Pace

- **Every run holds a heavy slot** (stage 2 runs Vivado synthesis; later stages run implementation): `take_heavy_slot.sh`, text prefix `333`, `Vivado impl`, the `peak <N>G` that `resources/vivado_peak.py <id>` gives for the design (5G to 5.5G for the pilots, 3.5G to 4G for the benchmark tasks, never lowered), scope `MemoryMax` = the declared peak plus 3 GiB, `nice -n 15`, `FDA_HEAVY_SLOT` and `FDA_SLOT_PREFIX=333` exported. A second slot, and so a second run at once, only when `take_heavy_slot.sh` admits it; otherwise the run waits and retries every two minutes, and never queues ahead of the partner project or other briefs (the script's fair queue decides). Up to **two lanes** of the queue run at once, each run only when `take_heavy_slot.sh` admits its slot; the partner project keeps first claim (its PL1 holds a slot, DP2 none; WK1 at 15:13 on 20 Dec runs whatever the usage, so a lane yields and the stop at 94 % leaves headroom). Each lane waits 120 s after every release before taking the next slot (a lane that retakes within the second shut others out on 19 Dec). Wall time of a run is not comparable with a run alone and is recorded as measured. Posts in `_handoff/confer_2026-12-07.md` at each slot take and release.
- Scoring (the benchmark grader, the 327 trace) has its own light lock `runs/_logs/score.lock`, one at a time, and needs no heavy slot.
- At the stage 9 pause the approval the run writes is recorded and **not approved**; no board is touched.

## Usage

Lane stop 96 %, executors stop at 95 % (`_handoff/usage_stops.md`, the coordinating session, 20 Dec 11:25; the week resets Mon 21 Dec 01:00). **No run starts at 94 % or above; all work stops at 95 %** with `BLOCKED: usage` after pushing. The weekly reading ("Current week (all models)" of `usage_check.sh`) is taken before each launch and after each run and recorded; 86 % at the start of this attempt. Expect the set to stop partway: the rest resumes after the reset at this same commit, in this same order, as part of the same set.

## Reporting

- Pilots: per design k/3 and overall k/18; the benchmark k/16. Each with a **95 % Wilson interval** (the `wilson` function of `tools/requirement_trace/trace.py`). These are **coarse rates**: three runs per pilot, one per task, one customer (a model), one setting, one week; the intervals are wide and the three runs of one design are not independent draws of "designs in general".
- A partial set is reported as partial, with the runs not made listed and why.
- Written to `results/rate_tracker.json` (one row per measured round) and `docs/success_rate.md`.

## Leak gate

`tools/prompts/leak_scan.py` over the kept records and `agent/tests/test_99_prompts.py` with `FDA_PROMPTS_DIR` at the pinned prompts, before every push of run records. The recorder cuts the harness's "Data files supplied" section and the register-map question text from the kept copies, and does not keep `oracle_calls.jsonl`. No prompt text in this file or the README.

## What is not claimed

A rate for real customers; a rate under `standard` or `strict`; anything about the 8 held-out benchmark tasks (not opened, not run); a comparison with earlier rounds (this is the first row); that two lanes at once do not change wall time (they do). Interviews and designs vary from run to run, so a different draw can differ.

## Known issues carried, not fixed during the set (planner, 2026-12-19)

- Gate-defer bug (338): at stage 2 the customer-requirements gate can count a method as failed when its only failing evidence is a gate that cannot run yet (for example post_route:setup). A run whose stop line is that kind of problem is labelled "gate-defer bug (338)" in `rate_tracker.json` and listed apart in the report, so the rate is read with and without them. Neither the code nor this pre-registration changes.
- Simulate calls that go idle for the 1800 s tool limit are a known issue: recorded, never retried by hand.
- Benchmark task amendment: `t1_debounce_bank` takes input 0 from BTNC (the board has only sixteen switches); flagged to the planner.

## Added for attempt 3

- **Order:** pilots p1 to p6 at r1, then r2, then the 16 benchmark development tasks, then pilots r3. If usage stops the set, the pilots r1 and r2 and the benchmark come first; r3 may be missing and the pilot rate is then reported as k/n with the n actually run.
- **Private manifest:** the benchmark grader (`benchmark/tools/run_task.py`) does not read the private `MANIFEST_full.json`, so scoring does not need the owner's re-freeze of it for the three SW0 tasks; that re-freeze is still the owner's open step and is noted in the report.
- **Stop class and customer gate:** every run records the customer-gate outcome and a stop class (old/new, grouped), including the 338 gate-defer label from the section above (340 is in this code, so a recurrence is a finding).
- **Owner bring-up:** the attempt-2 run directory of p2 r1 (`_worktrees/333-rate/runs/20261219-142756-ef3a/`) is reserved for the owner and is not touched; this attempt uses its own `runs/` in `_worktrees/333-rate3`.

## Amendment 2026-12-20 11:29: usage limits (coordinator, before any record)
The owner wants 5 % left for himself: lane stop 94 %, executors stop at 93 %. **No run starts at 92 % or above; all work stops at 93 %.** This replaces the 94 / 95 figures above; nothing else changes. Runs already started continue to their end.

## Amendment 2026-12-20 21:17: usage limits (coordinator, owner request, resume)
Lane stop 99 %, executors stop at 98 % until the Mon 21 Dec 01:00 reset. **No run starts at 96 % or above; all work stops at 98 %.** Replaces the 92/93 amendment. The recorder now writes the pre-registered code commit (`ad5cce61e07a6713299175afc17395889b601f41`) in every record (the first record shows UNSET by a recorder default; the commit is the one in this file). Runs resume from p2 r1; nothing else changes.

## Amendment 2026-12-21 01:35: usage limits for the new week (planner interim, before the first new run)
The week reset at Mon 21 Dec 01:00 (reading 0 %). Interim stop until the coordinating session sets new-week stops: **no new run starts at 28 % weekly usage or above; all work stops at 30 %** (`BLOCKED: usage`, after pushing). `START_LIMIT` in `run_one.sh` is 28. If `_handoff/usage_stops.md` gains a new-week executor stop dated 21 Dec, that stop applies (start limit = stop minus 2) and is recorded here as a further amendment. Replaces the 96/98 amendment; nothing else changes. Runs resume from p5 r1 at the same code commit.

## Amendment 2026-12-21 01:35: pins named (333_comparison_rules.md section 4; changes no run setting)
- Model and reasoning effort per role: the Claude Code arm runs every agent role (rtl, tests, clarify, doc, and the others the run records in `role_usage.jsonl`) on `claude-sonnet-5-5` at reasoning effort `medium` (`--cc-model claude-sonnet-5-5`, `--cc-effort` default `medium`; the recorded calls of p1 r1 show model `claude-sonnet-5-5`, effort `medium` on all 23 calls).
- Oracle (customer simulator, `--oracle claude_code`): model `claude-haiku-5-5` (the `--oracle-cc-model` default); the harness passes no effort for it, so the Claude Code CLI default applies (none is recorded in `oracle_calls.jsonl`).
- `agent_commit`: UNSET in the record of p1 r1 only (recorder default, fixed after p1); every later record carries `ad5cce61e07a6713299175afc17395889b601f41`.

## Amendment 2026-12-21 08:58: new-week usage stop set (`_handoff/usage_stops.md`, 21 Dec 08:56)
The FPGA Force executor stop for the week is 59 %. **No run starts at 57 % weekly usage or above; all work stops at 59 %** (`BLOCKED: usage`, after pushing). `START_LIMIT` in `run_one.sh` is 57. Replaces the interim 28/30 amendment; nothing else changes. Runs resume and continue at the same code commit.

## Amendment 2026-12-21 22:07: re-pin after a flow fault (planner, owner decision 21 Dec)
Five development-task runs (t1_bcd_updown, t1_elevator_fsm, t1_gray_stepper, t1_lfsr_dice, t1_pattern_sequencer, r1) failed on a flow fault in the ILA debug build (Ipptcl 7-1624; brief 350, PR #485), not on the agent's work. The owner chose to fix, re-pin and re-run. **Agent code from now on: `0577d90a6a8620b4f0fa2452227c638555b6acff`** (branch `pin-333b`) = `ad5cce61e` plus only brief 350's four commits (e68341052, 6811820e1, f43bcf992, 043f63cdb, cherry-picked); `R333_COMMIT` in `run_one.sh` is set to it and the worktree's agent code equals it. The 19 earlier records keep `ad5cce61e`; the five fault records move unchanged to [superseded_ila_fault/](superseded_ila_fault/) and are not scored; the five are re-run first at the new pin, then the rest of queue.txt in order. The recorder's cut list gains the register-map question and reason wording found by leak_scan in t1_lfsr_dice r1, and also covers the kept `*.log` files. Nothing else changes.
