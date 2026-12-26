# 326: p5 r4 (async FIFO) and p6 r4 (glitch-free clock mux) again, after fixes 314 to 325: pre-registration

Written from `date` at commit time (see the commit), before any scored run. Repeats [324's method](../324_p5r3_p6r3_rerun/PREREG.md) and, through it, [310's](../310_failed_pilots_rerun/PREREG.md); where this file is silent, those rules hold.

## Question

In brief 324 both runs stopped at the stage 2 visit limit on the gate line "rtl: did not run" before any Vivado build, so the fixes of 314 to 322 (refused build is not a visit, bounds skipped beside a design clock group, clock objects for muxes, the Architect passage on `clock_pin`) were not exercised. Brief 325 made the harness write the RTL record itself (`build(until="rtl")`), accepted generate-block pin names with a dot, and refused the frozen architecture file to later roles. These two runs are the first live test of 314 to 325 together. Whether the 310 and 324 stop causes recur is the question.

## Runs

Two runs, one at a time, in this order: **p5_async_fifo r4, then p6_glitchfree_mux r4** (new draws, not repeats of the 310 or 324 records). Specs and data unchanged: `pilots/209/<id>/spec.md` and `data/`. **n = 1 per design: this cannot show a rate, only whether a stop cause recurs.**

## Settings (same as 324 except the agent commit and the prompts pin)

- Agent: main at commit `a93e54bca27b864260f11c337f05ca3166d75967` (merge of #456, which includes 325), worktree `_worktrees/326-rerun` (branch `b326-rerun`).
- Command: `python -m agent run pilots/209/<id>/spec.md --name <id>_r4 --board kr260 --review off --interview off --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code` (`--oracle-cc-model` at its default, claude-haiku-5-5). No `--max-usd`.
- Caps: as 310 and 324 (run turns 300 scaled with the number of blocks, at most 900; wall 21,600 s per run; 4 visits per stage, stage 2: 6; per-turn caps from the stage table).
- Prompts: private knowledge repository checked out at `a9871e5` (`_worktrees/kb-prompts-pin`, read only, never moved; `FDA_PROMPTS_DIR`/`FDA_KNOWLEDGE` set to it). `prompts/MANIFEST.json` there has SHA-256 `539ca09c5d42f6c76b3eda4fc6584e88eea316760a0697f0b76d4a88730fe530`, equal to `manifest_sha256` in `agent/core/prompts_pin.json` at the agent commit. 324 used `4ae9ed6`.
- Claude Code CLI: the pinned copy of 2.1.321 at `_worktrees/307-evalbin/bin/claude` (a real file), SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`, first on PATH; the version is checked before every launch (mismatch = PREFLIGHT_FAIL, no record, stop flag). `~/.claude/settings.json` is not edited by the executor; the pinned copy and the arm's per-turn `DISABLE_AUTOUPDATER=1` cover auto-update. No `apt`, `pip` or Docker pulls during the runs.
- Other tools: Vivado 2026.1 (flow default), Verilator 5.048 (`~/.local/opt/verilator-5048`), venv `_worktrees/88-venv`.
- Pace: one run at a time, each inside a heavy slot (`take_heavy_slot.sh`, prefix `326`, `peak 6G` declared as in 324 because `vivado_peak.py` has only a 4G default for these designs, `Vivado impl`, `FDA_HEAVY_SLOT` exported, scope `MemoryMax=7G`, `nice -n 15`). If the script refuses (partner-project jobs have priority) the run waits and retries; it never queues ahead. Posts in `_handoff/confer_2026-12-07.md` before and after each run. Scoring needs no lock.

## Subscription only

The arm's environment holds no `ANTHROPIC_API_KEY`. Per run, `apiKeySource` is recorded from every init event and, for text calls, from the `login` field. Expected `none`. Any other value, or any `model_calls.jsonl` row whose endpoint is not `claude_code`, is an infrastructure stop.

## Primary measure

Each run reaches stage 9 (bitstream, paused at the programming approval; nothing is programmed, no board) **with every gate passing**, read as in 310 and 324: (a) the summary stop is the stage 9 programming-approval pause, (b) the final `build/base/gates.json` has `pass: true`, (c) every entry of `gates_last` in the run summary is true. Result 0, 1 or 2 of 2, beside 0 of 2 in 310 and in 324 for these slots.

## Secondary measures (per run)

- Whether 325's `ensure_rtl_record` fired, and its elaboration result; whether stage 2 passed; the first failing gate; where the run stopped. 325 states a side effect: stage 2 may pass on the RTL record alone with constraints left to stage 3.
- Which 314, 317, 319 and 322 paths fired, found by searching the run's records: refused-build waits and the refused-build record; `clock_pin` / `clock_object` / `clock_muxes` declarations and their cascades; flow bounds skipped beside a design clock group.
- Any architecture change request and its approval record; visits per stage; wall time; Vivado scope peak; Claude Code's plan-cost estimate; weekly usage before and after; `apiKeySource` on every call.

## Diagnosis and stopping rules

A run short of clean stage 9 is diagnosed as in 310 and 324 (first failing gate, what the agent tried, why it did not converge, trace reference), and the cause is said to be old (310 groups A to D, 324 "rtl: did not run") or new. Recommendations only; the agent is not changed. A failure outside the agent (CLI, token, tool server, slot, machine) is infrastructure: recorded, re-run once, a second such failure is NOT RUN with evidence.

Usage (owner via the coordinating session, 18 Dec: this lane stops at 70 %, executors at 69 %): 60 % at 10:24 on 18 Dec. `usage_check.sh` before each run and about every 20 minutes ("Current week (all models)"). **No run starts at 66 % or above; all work stops at 69 %** with BLOCKED: usage (commit and push first). Readings are recorded before and after each run (shared with other sessions; whole percent, coarse).

## Also in this brief (no extra runs)

A per-stage outcome file for the partner project (`stage_outcomes.json`) read from the committed records of 310, 324 and 326; and a read-only check of every place where an approval resumes a paused run or lets a held action go ahead (fingerprint, re-check before the action, single use). Both are described in the report.

## What is not claimed

No rate and no significance from n = 1 per design; a clean run would show a stop cause did not recur once, not that it is gone; a stop would show one recurrence or a new cause. The plan cost estimate is Claude Code's own figure, not a bill. The agent is not changed in this brief.
