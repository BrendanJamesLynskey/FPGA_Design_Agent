# 310: the three failed pilot designs again, after the 308 and 309 fixes: pre-registration

Written 2026-12-11 08:29 GMT (stamped from `date` at commit), before any scored run. Repeats [307's pre-registration](../307_failed_pilots_cc/PREREG.md); where this file is silent, 307's rules hold.

## Question

Brief 307 put 5 of 9 runs on these three pilots (p4_fir_dsp, p5_async_fifo, p6_glitchfree_mux) at the stage 9 pause. Brief 308 showed those five are clean once the MTBF parser and the stage-6 gate are fixed; brief 309 fixed the four flow faults that stopped the other four runs. This brief measures the same 9 runs on main after both fixes. **Only the agent changed between 307 and 310** (same specs, same pinned CLI copy, same model and flags), so the comparison with 307 is close to an A/B on the agent, but with n = 3 per design and model sampling noise (single draws): no significant difference is claimed from these counts.

## Runs

p4, p5, p6 x 3 runs = 9, one at a time, in 307's order: p4 r1, p5 r1, p6 r1, p4 r2, p5 r2, p6 r2, p4 r3, p5 r3, p6 r3. Specs and data unchanged: `pilots/209/<id>/spec.md` and `data/`.

## Settings (all runs identical, same as 307 except the agent commit)

- Agent: main at commit `da750a399` (merge of #440, which holds 308 and 309), worktree `_worktrees/310-rerun` (branch b310-rerun).
- Command: `python -m agent run pilots/209/<id>/spec.md --name <id>_r<k> --board kr260 --review off --interview off --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code` (`--oracle-cc-model` at its default, claude-haiku-5-5). No flag of 307 is renamed or removed. `--max-usd` absent as in 307 (no per-call cost on the plan).
- Caps: as 307 (run turns 300 scaled with the number of blocks, at most 900; wall 21,600 s per run; 4 visits per stage, stage 2: 6; per-turn caps from the stage table).
- Knowledge bank and prompts: pin in `agent/core/prompts_pin.json`, KB commit `57dc8ca04c16bc99d9f780377e7d21c7bfe3cff8` (checkout `_worktrees/kb-prompts-pin`, `FDA_KNOWLEDGE`), the same as 307.
- Claude Code CLI: the pinned copy of 2.1.321 at `_worktrees/307-evalbin/bin/claude` (a real file), SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`, first on PATH; the version is checked before every launch (a mismatch = PREFLIGHT_FAIL, no run record, stop flag). **Auto-update setting:** `~/.claude/settings.json` has no `env.DISABLE_AUTOUPDATER` at the start of this brief (307's PREREG said it had; it is absent now). It is not edited here (the executor does not change the owner's settings; reported to the planner); the runs are protected by the pinned copy (not subject to the updater) and by the arm, which sets `DISABLE_AUTOUPDATER=1` in every turn's environment (`agent/claude_code_arm/arm.py`). No `apt`, `pip` or Docker pulls during the runs.
- Other tools: Vivado 2026.1 (flow default), Verilator 5.048 (`~/.local/opt/verilator-5048`), venv `_worktrees/88-venv` (Python 3.12.3).
- Pace: one run at a time, each inside a heavy slot (`take_heavy_slot.sh`, `peak 6G` declared: `vivado_peak.py` has no samples and gives its 4G default; 307's measured peaks were up to 4.2 GiB, so 6G is the honest declaration; `Vivado impl`; `FDA_HEAVY_SLOT` exported; scope `MemoryMax=7G`; `nice -n 15`). Scoring needs no lock (read from each run's own records once it has ended). These cannot change after the first scored run.

## Subscription only

The arm's subprocess environment holds no `ANTHROPIC_API_KEY` (`env | grep -c ANTHROPIC` gives 0 in the launching shell). Per run, `apiKeySource` is recorded from every init event, and for the text calls (no init event: the doc writer and the oracle) from the `login` field brief 309 added (the CLI's own `auth status`). Expected: `none` (subscription login) on all. Any other value, or any `model_calls.jsonl` row whose endpoint is not `claude_code`, is an infrastructure stop (BLOCKED).

## Primary measure

Runs that reach stage 9 (bitstream, paused at the programming approval; nothing is programmed, no board) **with every gate passing**, out of 9, beside 307's 5 of 9 (clean only after 308's recompute: strictly 0 of 5 in 307's own gate record).
How gates are read (after 308): a run counts as clean when (a) its summary stop is the stage 9 programming-approval pause, (b) the final `build/base/gates.json` has `pass: true` (no failed gate at any stage, including `post_route_bus_skew_met`), and (c) every entry of `gates_last` in the run summary is true. Also reported: runs that reach the pause at all (307's criterion), and for each such run any gate that is false.

## Secondary measures (per run)

As 307: stop cause classed as output limit / constraints / design standards / verification / run limit / infrastructure / other; stage visits; cut-off replies; wall time; Vivado peak (scope peak, a lower bound); `plan_cost_estimate_usd`; weekly-usage reading before and after. Plus: whether any 309 path fired in the run, found by searching the run's records, with the evidence file: an architecture change request and its approval record; the block-RAM FIFO line from `xpm_cdc`; a report-gate finding routed to stage 3; a spec port name mapped to the board's; and the `apiKeySource` on every call, text calls included.

## Infrastructure rule

As 307: a run that fails for a reason outside the agent (CLI, token, tool server, slot, machine) is classed infrastructure, recorded, and re-run once; a second infrastructure failure of the same slot is recorded as NOT RUN with the evidence.

## Usage and stopping rules

Owner limit 75 % this week (the weekly reading was 53 % at 08:28 on 11 Dec; resets 14 Dec 00:59). `usage_check.sh` before every run and about every 20 minutes. **No new run at 70 % or above; stop all work at 73 %** (commit and push, then BLOCKED). The reading is recorded before and after each run. Usage cost per run is the whole-percent change (shared with other sessions: coarse).

## What is not claimed

Not a significant difference; single draws (three per design is a spread, not a rate); the plan cost estimate is Claude Code's own figure, not a bill; the agent is not changed in this brief: fixes are recommendations only.

## Amendment 1: two runs at a time from run 4 (owner via the planner, 2026-12-11 12:29 GMT)

The owner asked for parallel runs. Runs 1 to 3 (p4 r1, p5 r1, p6 r1) ran one at a time and had already finished. **Runs 4 to 9 run two at a time**, still started in the pre-registered order: p4 r2 was already running and keeps running; p5 r2 starts now as the second; then p6 r2, p4 r3, p5 r3, p6 r3, each started when one of the two running runs ends. Never three at once. The model, flags, pinned CLI, knowledge bank pin, specs and caps are unchanged. Each run still holds its own heavy slot (own lock text, `peak 6G`, scope `MemoryMax=7G`); the second run takes slot 2 only when `take_heavy_slot.sh` admits it (more than 12 GB free, load under 6, both peaks within the two-at-once 8G cap) and waits and retries otherwise. **Wall time and Vivado waits of runs 4 to 9 are not comparable with 307 or with runs 1 to 3** (two runs share the machine and the plan's rate limits; agent wall time includes waits). The usage rules are unchanged (no new run at 70 % or above, stop all work at 73 %). The results README records which runs overlapped (start and end times in each `run_record.json`). This changes no measured outcome definition, only the pace; the pace rule in the checklist ("cannot change after the first scored run") is departed from on the owner's instruction, and that is stated here.
