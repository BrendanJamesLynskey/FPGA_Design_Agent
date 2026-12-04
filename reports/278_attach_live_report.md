# Brief 278: one live change run with `resume --attach`

Headline: in a live run, all four roles (Clarifier, Modeller, Verifier, Designer) each read the attached change file, the change was made in spec, model, bench and RTL, and the agent's own stage-2 checks passed. One counted run on one design; the checks are the agent's own, not independent.

PR: (see the pull request for branch `b278-attach-live`; not merged). Results: `results/278_attach_live/` (README, PREREG, inputs, records).

## Done
- Pre-registered (and pushed before run 1) in `results/278_attach_live/PREREG.md`; amendment 1 records the harness fault of run 1 before run 2.
- Design: the agent's own `t1_dimmer_counter` from recorded run 20261102-135505-a8f2 (`results/68_agent_docs/...`), a small design that run took through stages 0 to 8. Change detail only in the attached file `inputs/t1_step_and_wrap_change.md` (new RW STEP register, new RO WRAP_COUNT register, six worked examples); request text "apply the attached change", `--kind spec`.
- Run 1: harness fault (environment had no `mcp` package and no repo on the path, so the agent's tool server failed; the Clarifier had no tools, 0 tool calls). Not counted; records kept.
- Run 2 (counted): `claude_code`, `claude-sonnet-5-5`, effort medium, stages 0 to 2, 103 turns, 1,163 s, 4.08 USD plan-cost estimate. Per role, one read of `docs/change_inputs/t1_step_and_wrap_change.md` each (Clarifier at 4.8 s, Modeller 347.4 s, Verifier 369.9 s, Designer 653.3 s); no write or refusal on that folder. No role's reply names the file; its content shows in the outputs.
- Site: `changes.yaml` entry and `merged_prs.json` line (number 407, the next number after 406 at the time of writing; correct it if the PR gets another), regenerated.
- No code change was needed: no role failed to read the file.

## How it was verified
- Read counts from the run's tool audit log (`t1_dimmer_counter/build/audit.jsonl`), extracted in `records/scores.json`, cross-checked against the stream logs of each model call.
- Stage 2 gates from `records/run2/summary.json`; simulation seeds 1 to 3: 10 cases each, 0 failures. Diffs in `records/run2/`.
- `site/export.py`, `site/build.py`, `pytest site/tests` run with the site venv (results in the PR checks).

## What is illustrative
- n = 1 counted run, one design, one change. Passing is the agent's own bench; nothing independent checked the two registers.

## Known gaps
- Stage 2 only; no rebuild, timing, power or board. The source design's own stage 9 had failed.
- The Designer did not read the file during its three planning-stage calls; it read it at stage 2.
- Python environment: the repo `.venv` is a self-referencing symlink on this machine, so the run used another worktree's venv (`88-venv`, which has `mcp`, `langgraph`) with `PYTHONPATH` set. Not a code fault.

## Gotchas
- `resume` through the Claude Code harness needs `mcp` importable and the repo on `PYTHONPATH` for the tool server (it is started as `python -m agent.mcp_server` from a temp directory). Without them the role gets no tools and the run fails stage 0 five times without a clear message about the cause (`mcp_servers[...].status: failed` in the init record only).
- `python -m agent resume` has no `--name` flag.
- An access key was copied into the worktree as `.env` (ignored by git) and removed at the end.
- Never used `git stash`.

## Course impact
None.

## Follow-ups for the planner
- Consider making a failed tool-server start (init record `status: failed`) an immediate stop with a plain message, instead of five wasted visits.
- Consider a run with a Designer-only-readable control (before 275) to compare, if a with/without number is wanted.
