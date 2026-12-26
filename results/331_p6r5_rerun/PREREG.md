# 331: p6 r5 (glitch-free clock mux) again, after fixes 329 and 330: pre-registration

Written from `date` at commit time (see the commit), before the scored run. Repeats [326's method](../326_p5r4_p6r4_rerun/PREREG.md) for one run and, through it, 324's and 310's; where this file is silent, those rules hold.

## Question

In brief 326 p6 r4 passed stage 2 only on its sixth and last visit, after the agent replaced the transceiver reference-clock buffer `IBUFDS_GTE4` with a plain `IBUFDS` to satisfy STD-CLK-01 (which did not know `IBUFDS_GTE*` as a clock source). The constraints stage wrote `IBUFDS_GTE4` back, the snapshot check failed, and no stage 2 visit was left, so the run stopped at stage 3 and stages 4 to 9 have never run for this design. Brief 329 made GTE buffers clock sources for STD-CLK-01, added STD-CLK-05, reserved a stage 2 visit, capped the constraints stage at 40 turns, and made the stage 9 programming approval a hash-bound, single-use file. Brief 330 added the declared `gt_refclk: true`, the `release` stamp on call-hint records and the slot prefix. This is the first live run of 329 and 330 together. Whether the 326 stop recurs is the question.

## Run

One run: **p6_glitchfree_mux r5** (a new draw, not a repeat of the 310, 324 or 326 records). Specification and data unchanged: `pilots/209/p6_glitchfree_mux/spec.md` and `data/`. **n = 1: this cannot show a rate, only whether the 326 stop cause recurs.**

p6 targets the KR260 and selects its clock from the PC through the SEL register; it has no switch input and does not read SW0 (327's exclusion of p6 was a mistake). If the run's RTL or XDC ever names a board switch the run stops with `BLOCKED: SW0`.

## Settings (same as 326 except the agent commit and the prompts pin)

- Agent: main at commit `ea09043bff5b7cc13785db05b044a03a42a89808` (merge of #462; includes 329 and 330), worktree `_worktrees/331-rerun` (branch `b331-rerun`).
- Command: `python -m agent run pilots/209/p6_glitchfree_mux/spec.md --name p6_glitchfree_mux_r5 --board kr260 --review off --interview off --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code` (`--oracle-cc-model` at its default, claude-haiku-5-5). No `--max-usd`.
- Caps: as 310, 324 and 326 (run turns 300 scaled with the number of blocks, at most 900; wall 21,600 s; 4 visits per stage, stage 2: 6, plus the reserved stage 2 visit of 329 reached by route; the constraints stage 40 turns by 329; per-turn caps from the stage table).
- Prompts: private knowledge repository, read only, never moved, at `_worktrees/kb-prompts-pin` (HEAD 7053a8b, whose prompts are identical to the pinned `765de74`: `git diff 765de74 HEAD -- prompts` is empty). `FDA_KNOWLEDGE` and `FDA_PROMPTS_DIR` point at it. `prompts/MANIFEST.json` there has SHA-256 `2150175be9b009f0785642a5e45d8e4681485bfaf2aa960d4d36e42d84e7ab9c`, equal to `manifest_sha256` in `agent/core/prompts_pin.json` at the agent commit.
- Claude Code CLI: the pinned copy of 2.1.321 at `_worktrees/307-evalbin/bin/claude` (a real file), SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`, first on PATH; the version is checked before the launch (mismatch = PREFLIGHT_FAIL, no record, stop flag). `~/.claude/settings.json` is not edited by the executor; the pinned copy and the arm's per-turn `DISABLE_AUTOUPDATER=1` cover auto-update. No `apt`, `pip` or Docker pulls during the run.
- Other tools: Vivado 2026.1 (flow default), Verilator 5.048 (`~/.local/opt/verilator-5048`), venv `_worktrees/88-venv`.
- Pace: the whole run inside one heavy slot (stage 2 already runs Vivado synthesis): `take_heavy_slot.sh`, prefix `331`, `peak 5G` declared (the figure `vivado_peak.py p6_glitchfree_mux` gives), text includes `Vivado impl`, `FDA_HEAVY_SLOT` exported, `FDA_SLOT_PREFIX=331` exported so the call-hint records carry `slot_wait_s`, scope `MemoryMax=7G`, `nice -n 15`. The run starts only at load under 6. If the script refuses (partner-project jobs have priority) the run waits and retries; it never queues ahead. Posts in `_handoff/confer_2026-12-07.md` before and after the run. Scoring needs no lock.
- Approval: at the stage 9 pause the approval file the run writes is recorded (its bitstream SHA-256) and **not approved**; the board is not touched.

## Subscription only

The arm's environment holds no `ANTHROPIC_API_KEY`. `apiKeySource` is recorded from every init event and, for text calls, from the `login` field. Expected `none`. Any other value, or any `model_calls.jsonl` row whose endpoint is not `claude_code`, is an infrastructure stop.

## Primary measure

The run reaches the stage 9 programming-approval pause **with every gate passing**, read as in 310, 324 and 326: (a) the summary stop is the stage 9 programming-approval pause, (b) the final `build/base/gates.json` has `pass: true`, (c) every entry of `gates_last` in the run summary is true. Result 0 or 1 of 1, beside 0 of 3 in 310, 324 and 326 for this slot.

## Secondary measures

- Did the Architect declare `gt_refclk: true` on the MGTREFCLK port's domain (330)?
- Did STD-CLK-01 and STD-CLK-05 pass, and through which of their paths (XDC pin, declaration, or name guess)?
- Was the reserved stage 2 visit used (`run.entered_by_route`)?
- Did the constraints stage stay within 40 turns?
- Visits per stage; the first failing gate, if any.
- WNS and WHS from the timing report; wall time; Vivado scope peak; Claude Code's plan-cost estimate; weekly usage before and after; `apiKeySource` on every call.
- Whether `_handoff/fpga_agent/resources/call_hints.jsonl` gained hint and actuals pairs for the run's Vivado calls, with `release` and `slot_wait_s` set.

## Diagnosis and stopping rules

A run short of a clean stage 9 pause is diagnosed as in 326 (first failing gate, what the agent tried, why it did not converge, trace reference), and the cause is said to be old (310 groups A to D, 324 "rtl: did not run", 326 IBUFDS swap) or new. Recommendations only; the agent is not changed. A failure outside the agent (CLI, token, tool server, slot, machine) is infrastructure: recorded, re-run once, a second such failure is NOT RUN with evidence.

Usage (the lane stops at 72 %, executors at 71 %): 67 % at about 18 Dec evening. `usage_check.sh` before the run and about every 20 minutes ("Current week (all models)"). **The run does not start at 69 % or above; all work stops at 71 %** with `BLOCKED: usage` (commit and push first). Readings before and after are recorded (shared with other sessions; whole percent, coarse).

## Leak gate

`agent/tests/test_99_prompts.py` runs with `FDA_PROMPTS_DIR` at the pinned prompts before the first push of any run record. The harness adds a data-file section to the specification, and the register-map question texts are prompt text: both are kept out of the committed records.

## What is not claimed

No rate and no significance from n = 1; a clean run would show the 326 stop did not recur once, not that it is gone; a stop would show one recurrence or a new cause. The plan cost estimate is Claude Code's own figure, not a bill. The agent is not changed in this brief.
