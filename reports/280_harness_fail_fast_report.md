# Brief 280: stop a run at once when the tool server fails to start; `resume --name`; a trace extract for live-run records

Headline: a run on the Claude Code arm now stops within about a second of a tool server failing to start, with nothing charged and no visit counted, instead of running five tool-less visits (brief 278, run 1: about 1.94 USD). Tested with canned init records and a small stand-in script; no live model run was made, so the real CLI's behaviour on a failed server is as recorded in brief 278's run 1, not re-observed.

PR: see the pull request for branch `b280-fail-fast` (not merged).

## Done
1. **Fail fast.** `agent/claude_code_arm/arm.py`: `mcp_fault(init)` returns the first server whose status is not `connected`; `claude_cli.run(..., abort_check=)` reads the stream file while the call runs and ends the call (SIGTERM, SIGKILL after 5 s) when the init event shows a fault. After the call, before the turns, tokens or role message are counted, a fault raises `HarnessFault` (a subclass of `ArmBlocked`, ahead of it in the lane error order). The graph's stage node answers with `stop: "harness fault: ..."`, gives the visit back (`visits_charged: 0`), and `summary.json` gets `harness_fault` (null otherwise). Exit status 5. The message names the server, its status and the likely cause (the Python that starts the server cannot import `mcp` or `agent`) and the interpreter path. `claude_code_calls.jsonl` keeps a row with `harness_fault` and zero turns and tokens. It is the only arm that starts a tool server (the Deep Agents arm runs tools in the same process), so there is no other arm to change.
2. **Doctor.** `python -m agent doctor` has two new required checks: `tool_server_python` (a child process with the environment the server gets imports `mcp` and `agent.mcp_server` with `sys.executable`; `--no-probe` only locates the modules) and `venv_link` (a `.venv` that links to nowhere, to itself or loops, or to a folder with no `bin/python`).
3. **`resume --name`.** Added to `resume`; validated with `design_name_problem` at the start; it replaces the directory name for the run's Config and for the bad-directory-name check; `resume.json` has `settings.name`. A run resume (`resume <run-id>`) refuses it with exit 2 and a plain line.
4. **Trace extract.** `python -m agent records <run-dir> --out <dir> [--file PATH ...] [--files-from FILE]` (`agent/records.py`): copies `summary.json`, `resume.json`, `role_usage.jsonl`; writes `tool_audit.jsonl` (time, UTC time, role, stage, tool, path, outcome ok/refused/error, rule), `audit_counts.json` (role, file, tool:outcome) and `records_manifest.json` (source SHA-256, filter, counts). No file content and no argument but the path is kept.
5. Docs in `docs/agent.md` (two new sections and a `resume --name` bullet), README row, site entry and `merged_prs.json` line.

## How it was verified
- `agent/tests/test_280_fail_fast.py` (21 tests): connected init continues and is counted (2 turns); failed init stops with `visits == {}`, zero turns, tokens and cost, one call file only, exit status 5; the summary field; lane order; the real watcher (`claude_cli.run` with a stand-in script) ends a call at the failed init in well under 20 s while the script would sleep 60 s, lets a connected call finish, and still times out; `venv_problem` cases (absent, dangling, self-link, no Python, good); doctor (injected runner, real interpreter); `resume --name` (bad name, directory name stood in for, run id refused, help); records (filter, no content, bare names, command, a recorded audit log `results/b100/agent/a/audit.jsonl` whose counts add up).
- Existing `test_claude_code_arm.py` end-to-end test adjusted to patch the new watched path.
- Full `agent/tests` run with `FDA_PROMPTS_DIR` at the pinned knowledge commit: see the result line in the PR description.

## What is illustrative
The failed-init stream is a canned record shaped like the real one (`mcp_servers[].status`); the stand-in script prints that line then sleeps. Real failed-server records from brief 278 run 1 carry the same field, but the `error` key is not known to exist in the real record (it is read if present).

## Known gaps
- Status `pending` in the init record counts as a fault, as the brief says. If a healthy server is ever reported `pending` at init, this would stop a good run; none was seen, none could be tested without a live call.
- The kill happens when the init line is seen: tokens the CLI already spent before that are not reported (the call has no result event), so the cost of the aborted call is not recorded.
- `records` reads the design's `build/audit.jsonl`; a run whose audit file is missing gets an empty `tool_audit.jsonl` and `audit_found: false` in the manifest.
- `records` output carries run summaries, which can include private prompt text fields: run `agent/tests/test_99_prompts.py` before pushing, as for any run record.

## Gotchas
- `.venv` is a tracked symlink in the repo pointing at the main checkout's `.venv` (an absolute path); in a worktree it resolves through the main checkout, so a broken main `.venv` breaks every worktree. The doctor now says so.
- Tests that start a runtime need `FDA_PROMPTS_DIR` at a knowledge worktree on the pinned commit.

## Course impact
None.

## Follow-ups for the planner
- When the next live run is made, use `python -m agent records` to build its `records/` folder (with `--file` for the files its brief names).
- Consider counting harness faults separately in any scored table (`summary.harness_fault` is not null).
