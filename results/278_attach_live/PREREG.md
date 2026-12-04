# Brief 278: pre-registration

Written 2026-12-04 before the live run, committed and pushed first.

## Question
After brief 275 (`resume --attach FILE`, folder `docs/change_inputs/`), does each of the four roles (Clarifier, Modeller,
Verifier, Designer) read the attached file in a live change run? In brief 272 run 2 only the Designer could.

## Design and change
- Design: the agent's own `t1_dimmer_counter` from the recorded run 20261102-135505-a8f2, as kept in
  `results/68_agent_docs/20261102-135505-a8f2/t1_dimmer_counter/` (stages 0 to 8 passed in that run; stage 9 failed). Not a LayerNorm design.
- Change: a new RW `STEP` register (button step size) and a new RO `WRAP_COUNT` register, defined only in
  `inputs/t1_step_and_wrap_change.md`. The request text is "apply the attached change" and nothing more; `--kind spec` is given because
  the request text matches no change class.

## Run
- n = 1 live run. A second run only after a harness fault (not a bad result), and then stated as such.
- Command: `python -m agent resume <design> "apply the attached change" --kind spec --attach <file> --harness claude_code
  --cc-model claude-sonnet-5-5 --cc-effort medium --verif-level V2 --stop-after 2` on origin/main `1ab1c054`, prompts at the pinned
  KB commit 57dc8ca, Claude Code CLI 2.1.321, hard timeout 3300 s. Simulation only, no Vivado, no heavy slot, no board.

## Pass criteria
1. The run record (tool-call logs) shows at least one read of a file under `docs/change_inputs/` by each of the four roles.
2. The change is made: a diff of the design shows both registers in spec, model, tests and RTL.
3. The design's own tests pass (the run's simulate and verification gates at stage 2). Labelled as the agent's own tests, not independent evidence.
Also reported (not part of pass): which roles' outputs cite the attachment; per-role read counts and first read time; turns, wall time and plan-cost estimate.

## Stopping rules
No score from any model. If a role did not read the file, the reason is taken from its log and reported; a fix is made only if small and code-only.

## Amendment 1 (2026-12-04, before run 2)
Run 1 hit a harness fault, not a result: it used a Python environment without the `mcp` package and without the repo on the path, so the
`fda` MCP server failed to start and the Clarifier ran with no tools (0 tool calls, five failed visits to stage 0). Run 1's records are kept in
`records/run1_harness_fault/`. Run 2 is the one live run that counts: same command, same design, same attached file, a Python environment that has the
dependencies (`mcp`, `langgraph`) and `PYTHONPATH` set to this worktree. Pass criteria unchanged.
