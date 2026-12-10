# 307: the three failed pilot designs through the Claude Code arm: pre-registration

Written 2026-12-09 22:5x (stamped from `date` at commit), before any scored run. The one smoke turn (below) is not a scored run.

## Question

Where does the agent stand now on the three pilot specs that never passed in brief 209 (0 of 9) and passed once in brief 224's second arm (1 of 8)?
This is **now against then, not a controlled A/B**: the harness (Claude Code arm on the subscription, not the API), the agent (main after briefs 224 to 306) and the knowledge bank all changed.

## Runs

p4_fir_dsp, p5_async_fifo, p6_glitchfree_mux, 3 runs each, 9 runs, one at a time, in the order p4 r1, p5 r1, p6 r1, p4 r2, p5 r2, p6 r2, p4 r3, p5 r3, p6 r3 (a usage stop still leaves one run per design). Specs and data are the unchanged `pilots/209/<id>/spec.md` and `data/`.

## Settings (all runs identical)

- Agent: main at commit `3646fbb39` (merge of #437), worktree `_worktrees/307-ccpilots` (branch b307-ccpilots).
- Command: `python -m agent run pilots/209/<id>/spec.md --name <id> --board kr260 --review off --interview off --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code` (`--oracle-cc-model` left at its default, claude-haiku-5-5, as in the smoke turn's config).
- Flags from 209 not carried over: `--max-usd 12` and `--model-config {"default": anthropic_api ...}` (the arm reports no per-call cost; the API endpoint is not used). `--max-usd` is therefore absent; the plan cost estimate is recorded but no dollar cap applies. All other flags of 209 exist unchanged. New since 209, left at their defaults: closure off, coverage loop, readiness, spec-return, docs on (these are the current main defaults).
- Caps (from the run's `config.json`, smoke turn): run limits turns 300 (scaled with the number of blocks, at most 900), wall 21,600 s per run, 4 visits per stage (stage 2: 6, as 209); per-turn caps from the stage table; the wall cap of a turn is the stage's seconds limit.
- Knowledge bank and prompts: the pin in `agent/core/prompts_pin.json`, KB commit `57dc8ca04c16bc99d9f780377e7d21c7bfe3cff8` (checkout `_worktrees/kb-prompts-pin`, `FDA_KNOWLEDGE`).
- Claude Code CLI: pinned copy of 2.1.321 at `_worktrees/307-evalbin/bin/claude` (a real file), SHA-256 `426c33815ca6645a772f722fbff10dbf2cbdb124a8aeab733c1365dbf8bbf61f`, first on PATH; version checked before every launch (a mismatch = PREFLIGHT_FAIL, no run record, stop). `DISABLE_AUTOUPDATER=1` is in `~/.claude/settings.json` `env` (and the arm sets it in the turn's environment). No `apt`, `pip` or Docker pulls during the runs.
- Other tools: Vivado 2026.1 (flow default), Verilator 5.048 (`~/.local/opt/verilator-5048`, from `tools.yaml`), venv `_worktrees/88-venv` (Python 3.12.3).
- Pace: one run at a time (no concurrency between runs), each inside a heavy slot (`take_heavy_slot.sh`, `peak 6G`, `Vivado impl`, `FDA_HEAVY_SLOT` exported, scope `MemoryMax=7G`, `nice -n 15`). Scoring needs no lock: the outcome comes from the run's own `summary.json` and trace, read once the run has ended. These cannot change after the first scored run.

## Subscription only (planner and owner, 2026-12-09)

- The turn's subprocess environment (`isolated_env` in `agent/claude_code_arm/arm.py`) holds only `PATH`, `HOME`, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_OAUTH_TOKEN`, `DISABLE_AUTOUPDATER`, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`, `LANG` and the access-key reference; no `ANTHROPIC_API_KEY` (the launching shell has none either: `env | grep -c ANTHROPIC` gives 0).
- Smoke turn (not scored; `--stop-after 1`, p4 spec, run `20261209-224257-059c`, 6 calls): the init event in `claude_code_calls.jsonl` reports `apiKeySource: "none"` in all 4 recorded CLI calls (the documented value for the OAuth subscription login), `claude_code_version` 2.1.321, and all 6 `model_calls.jsonl` rows have endpoint `claude_code`. The oracle used `claude_code`. So the arm runs on the plan only.
- Every run's `apiKeySource` is recorded in the results table. After each run a check confirms every `model_calls.jsonl` row has endpoint `claude_code`; a row on `openrouter` or `anthropic_api` stops the programme with BLOCKED. (The closure, latency and embed purposes default to OpenRouter in the model table but are off by default and unused with these flags.)

## Primary measure

Runs that reach stage 9 (bitstream, every gate, paused at the programming approval; nothing is programmed, no board) out of 9, set beside 209 (0 of 9) and 224 arm 2 (1 of 8).

## Secondary measures (per run)

Stop cause, classed as output limit / constraints / design standards / verification / run limit / infrastructure / other; stage visits; cut-off replies (`max_tokens` or the "reply too long" stop); wall time; Vivado peak (peak RSS of the scope); `plan_cost_estimate_usd` (sum over `claude_code_calls.jsonl`); weekly-usage reading (`_handoff/usage_check.sh`, whole percent) before and after; `apiKeySource`.

## Infrastructure rule

A run that fails for a reason outside the agent (CLI, token, tool server, slot, machine) is classed infrastructure, recorded, and re-run once. A second infrastructure failure of the same slot is recorded as NOT RUN with the evidence.

## Usage and stopping rules

Owner limit 50 % weekly (owner, 2026-12-09, raised from the brief's 48 %). Reading at 32 % before the smoke turn. `usage_check.sh` before every run and about every 20 minutes. **No new run at 47 % or above; stop all work at 50 %** (commit and push, then BLOCKED). The planner asked for the usage cost of each run: recorded as the percentage-point change across the run (a coarse, whole-percent figure shared with other sessions) next to the plan cost estimate.

## What is not claimed

Not a controlled comparison; single draws (three runs per design is a spread, not a rate); the plan cost estimate is Claude Code's own figure and is not a bill; the agent is not changed in this brief, so fixes are recommendations only.

## Amendments (not measurement choices)

- **2026-12-10, usage limit changes (owner, relayed by the planner).** At the first change (2026-12-09 about 22:45, before the first scored run) the limit was raised from 48 % to 50 % (no new run at 47 %). At the second change (2026-12-10 15:24, after run 9 had finished; the weekly reading was 46 % and no run was pending) the owner raised this lane's limit to 75 %: no new run at 72 % or above, stop all work at 75 %. This changed nothing in the runs, the settings, the order or the measures; all nine runs had already been started under the earlier thresholds and none was stopped or skipped by a usage rule.
- Slot and memory sampling: the run script samples the memory peak of the run's systemd scope every 20 s. Vivado may run in its own scope, so the figure is a lower bound for Vivado (stated in the results README).
