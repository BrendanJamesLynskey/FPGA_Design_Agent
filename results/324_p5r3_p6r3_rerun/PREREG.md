# 324: p5 r3 (async FIFO) and p6 r3 (glitch-free clock mux) again, after fixes 314 to 322: pre-registration

Written from `date` at commit time (see the commit), before any scored run. Repeats [310's method](../310_failed_pilots_rerun/PREREG.md); where this file is silent, 310's rules (and through it 307's) hold.

## Question

In brief 310 two of nine runs stopped for causes that looked like the flow, not the design: p5 r3 (async FIFO, stage 3 limit; 15 builds refused while other jobs held Vivado) and p6 r3 (glitch-free clock mux, stage 2 limit; 6 builds refused). Both were never re-run. Since then main gained a refused-build rule (314, 317: a refused build is explicit and not a stage visit), a flow that no longer writes bounds a design clock group overrides and gives clock muxes clock objects (319), and an Architect passage on `clock_pin` (322). Two live runs show whether the 310 stop cause recurs.

## Runs

Two runs, one at a time, in this order: **p5_async_fifo r3, then p6_glitchfree_mux r3** (the names of the 310 slots; these are new draws, not repeats of the 310 records). Specs and data unchanged: `pilots/209/<id>/spec.md` and `data/`. **n = 1 per design: this cannot show a rate, only whether the 310 stop cause recurs.**

## Settings (same as 310 except the agent commit)

- Agent: main at commit `7600e1a1b` (merge of #452), worktree `_worktrees/324-rerun` (branch `b324-rerun`).
- Command: `python -m agent run pilots/209/<id>/spec.md --name <id>_r3 --board kr260 --review off --interview off --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code` (`--oracle-cc-model` at its default, claude-haiku-5-5). No `--max-usd` (no per-call cost on the plan).
- Caps: as 310 (run turns 300 scaled with the number of blocks, at most 900; wall 21,600 s per run; 4 visits per stage, stage 2: 6; per-turn caps from the stage table).
- Knowledge bank and prompts: pin in `agent/core/prompts_pin.json`, KB commit `4ae9ed6be24962b63a4351730e9e1ab88b304618` (checkout `_worktrees/kb-prompts-pin`, read only, `FDA_PROMPTS_DIR`/`FDA_KNOWLEDGE`). This differs from 310's pin (`57dc8ca0...`): it holds brief 322's Architect passage; that is one of the things under test.
- Claude Code CLI: the pinned copy of 2.1.321 at `_worktrees/307-evalbin/bin/claude` (a real file), SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`, first on PATH; the version is checked before every launch (mismatch = PREFLIGHT_FAIL, no record, stop flag). **Auto-update setting:** `~/.claude/settings.json` has no `env.DISABLE_AUTOUPDATER` (as in 310); the executor does not edit the owner's settings. Protection: the pinned copy, and the arm sets `DISABLE_AUTOUPDATER=1` in every turn's environment. No `apt`, `pip` or Docker pulls during the runs.
- Other tools: Vivado 2026.1 (flow default), Verilator 5.048 (`~/.local/opt/verilator-5048`), venv `_worktrees/88-venv`.
- Pace: one run at a time, each inside a heavy slot (`take_heavy_slot.sh`, prefix `324`, `peak 6G` declared, `Vivado impl`, `FDA_HEAVY_SLOT` exported, scope `MemoryMax=7G`, `nice -n 15`). If the script refuses (partner-project jobs have priority) the run waits and retries; it never queues ahead. Posts in `_handoff/confer_2026-12-07.md` before and after each run. Scoring needs no lock. Brief 323 (code only) runs beside this one in another sub-agent with its own worktree.

## Subscription only

The arm's environment holds no `ANTHROPIC_API_KEY` (`env | grep -c ANTHROPIC` gives 0). Per run, `apiKeySource` is recorded from every init event and, for text calls, from the `login` field. Expected `none`. Any other value, or any `model_calls.jsonl` row whose endpoint is not `claude_code`, is an infrastructure stop.

## Primary measure

Each run reaches stage 9 (bitstream, paused at the programming approval; nothing is programmed, no board) **with every gate passing**, read as in 310: (a) the summary stop is the stage 9 programming-approval pause, (b) the final `build/base/gates.json` has `pass: true`, (c) every entry of `gates_last` in the run summary is true. Two runs: a result of 0, 1 or 2 of 2, beside 310's 0 of 2 for these slots.

## Secondary measures (per run)

Which fix paths fired, found by searching the run's records (the file list is the evidence): refusal waits and the refused-build record (314, 317); `clock_pin` / `clock_object` or `clock_muxes` declarations (319, 322); flow bounds skipped beside a design clock group (319); architecture change request and its approval record (309) and the stage budget it uses; first failing gate if any; visits per stage; wall time; Vivado scope peak; Claude Code's own plan-cost estimate; weekly usage before and after; `apiKeySource` on every call.

## Diagnosis and stopping rules

A run that does not reach clean stage 9 is diagnosed as in 310 (first failing gate, what the agent tried, why it did not converge, trace reference), and the cause is said to be the 310 cause (group C/A: refused rebuilds, ignored exceptions, stage visit limits) or a new one. Recommendations only; the agent is not changed. A run that fails for a reason outside the agent (CLI, token, tool server, slot, machine) is infrastructure: recorded, re-run once, a second such failure is NOT RUN with evidence.

Usage (owner, 17 Dec: lane stops at 60 %, executors at 59 %): 50 % at 10:03 on 17 Dec. `usage_check.sh` before each run and about every 20 minutes. **No run starts at 56 % or above; all work stops at 59 %** with BLOCKED: usage (commit and push first). Readings are recorded before and after each run (shared with other sessions; whole-percent, coarse).

## What is not claimed

No rate and no significance from n = 1 per design; a clean run would show the 310 stop cause did not recur once, not that it is gone; a stop would show one recurrence or a new cause. The plan cost estimate is Claude Code's own figure, not a bill. The agent is not changed in this brief.
