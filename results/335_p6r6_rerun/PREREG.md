# 335: p6 r6 (glitch-free clock mux) again, after fixes 334 (and 332's requirements gate): pre-registration

Written from `date` at commit time (see the commit), before the scored run. Repeats [331's method](../331_p6r5_rerun/PREREG.md) for one run and, through it, 326's, 324's and 310's; where this file is silent, those rules hold.

## Question

In brief 331 p6 r5 passed stages 0 to 8 and stopped at stage 9 on a missing `BRINGUP.md`: the run's turn cap was used up before stage 9, and two checks (`CLKMUX-SRC-GROUPED`, `STALE-EVID-01`) were open and the agent could not clear them. Brief 334 removed three causes: the XDC check no longer refuses the `-source` option of `create_generated_clock` (and the clock_mux findings carry the UG949 template), stage 9 has its own 30-turn reserve on top of the run cap, and constraint-file edits no longer make `sim` evidence stale. It also forwarded `FDA_SLOT_PREFIX` to the Claude Code arm's tool server. Brief 332 added a customer-requirements gate, so this is also its first live use on p6. Does p6 now reach the stage 9 programming-approval pause?

## Run

One run: **p6_glitchfree_mux r6** (a new draw). Specification and data unchanged: `pilots/209/p6_glitchfree_mux/spec.md` and `data/`. **n = 1: this cannot show a rate, only whether 331's stop recurs.**

p6 targets the KR260 and selects its clock from the PC through the SEL register; it has no switch input and does not read SW0. If the run's RTL or XDC ever names a board switch the run stops with `BLOCKED: SW0`.

## Settings (same as 331 except the agent commit and the prompts pin)

- Agent: main at commit `10a83485c` (merge of #465, which includes 332 and 334), worktree `_worktrees/335-rerun` (branch `b335-rerun`).
- Command: `python -m agent run pilots/209/p6_glitchfree_mux/spec.md --name p6_glitchfree_mux_r6 --board kr260 --review off --interview off --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code` (`--oracle-cc-model` at its default, claude-haiku-5-5). No `--max-usd`. Run by `results/335_p6r6_rerun/run_one.sh`.
- Customer-requirements gate (332): it is on in the code; 331's flags pass `--interview off` and they are kept. Whether the gate applied is recorded from the run (`customer_ledger.json`, the `customer_reqs` entry of `gates_last`, and the trace), not assumed.
- Caps: as 331 (run turns 300 scaled with the number of blocks, at most 900; wall 21,600 s; 4 visits per stage, stage 2: 6 plus the reserved stage 2 visit; the constraints stage 40 turns), plus the stage 9 reserve of 334 (30 turns, stage 9 only).
- Prompts: private knowledge repository, read only, never moved, at `_worktrees/kb-prompts-pin` (HEAD 2c915fd). `agent/core/prompts_pin.json` names `8210e93`; `git diff 8210e93 HEAD -- prompts` there is empty. `FDA_KNOWLEDGE` and `FDA_PROMPTS_DIR` point at it. `prompts/MANIFEST.json` there has SHA-256 `f5c0fb672ea3819e96b2cffd46c9ee64fb5fd4634a189cb9aecc83d39d492d77`, equal to `manifest_sha256` in `agent/core/prompts_pin.json`.
- Claude Code CLI: the pinned copy of 2.1.321 at `_worktrees/307-evalbin/bin/claude` (a real file), SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`, first on PATH; the version is checked before the launch (mismatch = PREFLIGHT_FAIL, no record, stop flag). `~/.claude/settings.json` is not edited by the executor (no `env.DISABLE_AUTOUPDATER` there, as at 331); the pinned copy and the arm's per-turn `DISABLE_AUTOUPDATER=1` cover auto-update. No `apt`, `pip` or Docker pulls during the run.
- Other tools: Vivado 2026.1 (flow default), Verilator 5.048 (`~/.local/opt/verilator-5048`), venv `_worktrees/88-venv`.
- Pace: the whole run inside one heavy slot: `take_heavy_slot.sh`, prefix `335`, `peak 5.5G` declared (the figure `vivado_peak.py p6_glitchfree_mux` gives), text includes `Vivado impl` and an expected end of about 240 minutes (331 took 213), `FDA_HEAVY_SLOT` exported, `FDA_SLOT_PREFIX=335` exported, scope `MemoryMax=7G`, `nice -n 15`. The run starts only at load under 6. If the script refuses (partner-project jobs have priority) the run waits and retries; it never queues ahead. Posts in `_handoff/confer_2026-12-07.md` before and after. Scoring needs no lock.
- Approval: at the stage 9 pause the approval file the run writes is recorded (its bitstream SHA-256) and **not approved**; the board is not touched.

## Subscription only

The arm's environment holds no `ANTHROPIC_API_KEY`. `apiKeySource` is recorded from every init event and, for text calls, from the `login` field. Expected `none`. Any other value, or any `model_calls.jsonl` row whose endpoint is not `claude_code`, is an infrastructure stop.

## Primary outcome

The run reaches the stage 9 programming-approval pause **with every gate passing**, read as in 331: (a) the summary stop is the stage 9 programming-approval pause, (b) the final `build/base/gates.json` has `pass: true`, (c) every entry of `gates_last` in the run summary is true. Result 0 or 1 of 1, beside 0 of 4 in 310, 324, 326 and 331 for this slot.

## Secondary outcomes

- Did the Constraints role write the UG949 generated-clock template, and did `CLKMUX-SRC-GROUPED` and `CLKMUX-NO-GROUPS` pass?
- Did `STALE-EVID-01` fire, and at which stage?
- Turns used per stage, and turns used of the stage 9 reserve.
- Visits per stage and the first failing gate, if any.
- WNS and WHS from the timing report; wall time; Vivado scope peak; Claude Code's plan-cost estimate; weekly usage before and after; `apiKeySource` on every call (expected none).
- Whether the customer-requirements gate applied (see above) and what it did.
- Whether `_handoff/fpga_agent/resources/call_hints.jsonl` gained hint and actuals pairs for the run's Vivado calls with `release` set, and `slot_wait_s` set on every actuals line, including the Vivado calls the model started itself (334 item 6's explanation: the prefix is now forwarded to the tool server).

## Diagnosis and stopping rules

A run short of a clean stage 9 pause is diagnosed as in 331 (first failing gate, what the agent tried, why it did not converge, trace reference), and the cause is said to be old (310 groups A to D, 324, 326, 331's three) or new. Recommendations only; the agent is not changed. A failure outside the agent (CLI, token, tool server, slot, machine) is infrastructure: recorded, re-run once, a second such failure is NOT RUN with evidence.

Usage: the lane stops at 80 % and executors at 79 % (`_handoff/usage_stops.md`). **The run does not start at 76 % or above; all work stops at 79 %** with `BLOCKED: usage` (commit and push first). 71 % at the start of this brief. `usage_check.sh` before the run and about every 20 minutes ("Current week (all models)"). Readings before and after are recorded (shared with other sessions; whole percent, coarse).

## Leak gate

`tools/prompts/leak_scan` over the run records, then `agent/tests/test_99_prompts.py` with `FDA_PROMPTS_DIR` at the pinned prompts, before the first push of any run record. No prompt text appears in this file or the README, not even the heading of the harness's data-files section; such text is kept out of committed records.

## What is not claimed

No rate and no significance from n = 1; a clean run would show 331's stop did not recur once, not that it is gone; a stop would show one recurrence or a new cause. The plan cost estimate is Claude Code's own figure, not a bill. The agent is not changed in this brief.
