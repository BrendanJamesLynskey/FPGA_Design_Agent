# Brief 282: a tool server still starting is not a fault; record what an aborted call cost

Headline: the Claude Code CLI (2.1.321) never reports a tool server's status again after the session init record, so a `pending` server cannot be waited for. `pending` therefore stays a harness fault, now with a message that names the CLI version and the way out, and a new `--allow-mcp-pending` setting lets a run continue past it. An aborted call now records any usage the stream held (or `null`, never 0, with the reason). No live model run was made.

PR: see the pull request for branch `b282-harness` (not merged).

## Done
1. **What the CLI does.** Read from the 2.1.321 binary's bundled code and the recorded real streams, not guessed. The init record's server status is one of `connected`, `failed`, `needs-auth`, `pending`, `disabled`; a server still connecting (the CLI connects servers without blocking by default) is written as `pending`. The stream-json `system` events are `init`, `thinking_tokens`, `status` (compaction, permission mode), `notification` and a few others; none reports a server. The control request `mcp_status` exists only for a host that talks to the CLI over stdin, which `claude -p` as the arm runs it does not. The recorded streams (`cc_real_stream_haiku_clarify.jsonl`, four `results/b100` streams) hold one init event and nothing about a server afterwards. So the second option of the brief applies.
2. **Pending.** `arm.mcp_fault(init, allow_pending)`; `Config.allow_mcp_pending` and `--allow-mcp-pending` (saved in `config.json`, kept by `resume`, off by default). With it, `pending` passes; `failed`, `needs-auth`, `disabled` and any other status still stop the run. The `pending` message gives the CLI version, says no later status exists, and names the hint (re-run, `doctor`, report the version, the flag).
3. **Aborted call cost.** `arm.aborted_usage(info)`: tokens from the result event, else the assistant events, else `null`; `plan_cost_estimate_usd` (Claude Code's own, from a result event) else `null`; `source`; `why_null`. It is written to the `claude_code_calls.jsonl` row (`aborted: true`, `tokens`, `aborted_usage`) and to `summary.json`'s `harness_fault`. The visit stays uncharged (meters and visit count untouched).
4. Docs (`docs/agent.md`), README row, site entry and `merged_prs.json` line.

## How it was verified
- `agent/tests/test_282_pending_and_cost.py` (20 tests) with canned streams `agent/tests/fixtures/cc_282_*.jsonl`: pending stops by default with nothing charged and the version and hint in the message; pending continues and is counted with the setting; failed and needs-auth still stop with it; the real watcher (stand-in script) stops at `pending` followed by no further event within seconds and lets an allowed one finish; the setting round-trips through `config.json` and exists on `run`; no later server status in any recorded real stream; aborted usage from a result event, from assistant events only, and `null` with a reason; row and summary content; meters at zero.
- `agent/tests/test_280_fail_fast.py` unchanged and passing. Full `agent/tests` result: see the PR description.

## What is illustrative
The `pending` fixtures are canned, shaped like the real init record; no real `pending` has been recorded (none in 119 inits). The "pending then connected" and "pending then failed" cases of the brief do not exist in the real CLI, so they are not tested as events; the failed case is tested as a `failed` init under the setting. The claim "no later status event" rests on the 2.1.321 binary and the recorded streams; a later CLI version could change it (the arm accepts only tested versions).

## Known gaps
- Usage visible before an abort is expected to be rare: the abort fires at the init record, so in practice the row will usually hold `null`. The code path with usage is tested only on canned streams.
- A run's totals still miss the aborted call's cost (by brief, the visit is uncharged); it is only in `aborted_usage`.
- `MCP_CONNECTION_NONBLOCKING=0` (named in the binary) would make the CLI connect before the init record; not set, its effect not observed without a live call.
- With `--allow-mcp-pending` a server that never comes up shows as tool-less role turns, the pre-280 behaviour.

## Gotchas
- `_stream_fault` is now one of two abort checks (`_stream_fault`, `_stream_fault_allow_pending`).
- Tests that start a runtime need `FDA_PROMPTS_DIR` at a knowledge worktree on 57dc8ca.

## Course impact
None.

## Follow-ups for the planner
- On the next live run, if a `pending` is ever seen, record it and consider trying `MCP_CONNECTION_NONBLOCKING=0` in `isolated_env`.
- Add `--allow-mcp-pending` to no run recipe unless a `pending` is seen.
