# The Deep Agents agent (brief 05b, F2 part 2)

A LangGraph graph (1.2.19) over the stage machine of [methodology.md](methodology.md), with Deep Agents (0.7.32)
sub-agents doing the work in each stage and the 05a core ([agent_core.md](agent_core.md)) as the only way to touch
files, tools and the board.

```
python -m agent run designs/t1_dimmer_counter/spec.md --board nexys_a7_100t \
    --interview oracle --hidden-spec <full spec> --review off --model openai/gpt-6-luna
python -m agent resume <run-id> [--rewind N] [--reply '{"decision": "approve"}']
```

Runs live in `runs/<run-id>/` (not committed): the design directory, `snap.git` (stage snapshots), `dcp/` (the
Vivado checkpoints of each stage end), `checkpoints.sqlite` (LangGraph), `summary.json`.

## The graph

`work -> gate -> review -> advance`, looped over stages 0-9 (`agent/graph/run.py`), then `document` at the end of the run.

| Node | Does | Decided by |
|---|---|---|
| work | the stage's sub-agent(s) act; stage 2 runs the Modeller, the Verifier and the Designer as separate sub-agents | the model, inside its role's view and the stage's tool list |
| gate | runs the flow's checks (lint, simulate in the container, build, gates, verif gates, bring-up) and `exit_check` | the flow's gate output only (`agent/graph/stages.py`) |
| review | writes `build/review/<nn>_<stage>.html` and `review_index.html`, snapshots files + `.dcp`, pauses for approve / edit / rewind when `--review on` | the reviewer (human, planner script, or `auto`), recorded in `BUILD_NOTE.md` |
| advance | next stage on pass; on a failure, the stage that owns the cause (`route_failure`) | the stage machine |
| document | at the end of every run (brief 68 C, `--docs on`, the CLI default): code drafts `handover.yaml` from the run's records, the Designer writes its prose, the flow renders `README.md` and `AGENT.md`; the DOC gate must pass (up to three Designer passes; it also rejects a gap that quotes a gate detail the run's own build records contradict, and requires re-measuring as the first next step after a build from an earlier Vivado release). A stop before a stage's gate (the visit limit) is recorded as `gated: false` and is not a result of that stage. Writes `summary.json` first (the handover cites it) and `doc.json` (the DOC result and `signed_off`) | code for every fact and gate result; the model for the prose only |

Limits: turns, seconds and USD per stage visit (`stages.MACHINE`) and per run (`RUN_LIMITS`), enforced before each
model call by the `Meter` (`agent/graph/llm.py`); at most 4 visits per stage (stage 2 has 6 in all, of which its own loop may use 5: see "Run limits" below; the constraints stage has 40 turns a visit, brief 329). Cost is only what the provider reports; for the `anthropic_api` endpoint (which reports tokens), it is computed from
the response `usage` and the model's price table, never estimated (brief 209b, [model_config.md](model_config.md#anthropic-api-cost-caching-temperature-budgets-brief-209b)).
The USD limits were sized for the default model (OpenRouter, a few hundredths of a USD per call, where the turn limits bind first); for a dearer model
`--budget-scale N` (or `budget_scale:` in a models file) multiplies every stage's USD limit and the default run cap by `N`, so a stage can use its turns.
An explicit `--max-usd` is kept as given. The run summary records `budget_scale` and `token_split` (input, output, cache write and cache read tokens).
`--max-tokens N` (brief 455, off by default) is a second stop beside it, counted as the run summary counts tokens (input with cache reads and writes, plus output): no model call starts
past it, and the call in progress ends. `--sim-only` (brief 455, needs `--stop-after` 2 or lower) ends stage 2 at simulation: no elaboration, synthesis, timing or resource gate runs, and
the summary says `sim_only`. Without it stage 2 ends with a synthesis.

Long replies (brief 224, [model_config.md](model_config.md#anthropic-api-cost-caching-temperature-budgets-brief-209b)): the `anthropic_api` client streams every
request; the `rtl`, `tests` and `constraints` purposes default to `writing_max_tokens` 64000 on `claude-sonnet-5-5` (the other purposes 16000), still set by
`options: {max_tokens: N}`; a high limit with a low `--max-usd` stops a run early (a full cut-off reply is charged at the limit). The stage-2 Designer is told to
write one file per call, smallest first. When a reply is cut off its tool call is lost, the files already written stay on disk, and the Designer is called
again inside the same visit (at most 3 times) with a note of the files in `rtl/` and the `architecture.yaml` blocks that still have no module. Two cut-off
replies of one role in a row with no file written between them (counted across visits) end the run with the stop reason `reply too long: no file written`
(and `stop_detail.kind` `reply_too_long`) instead of "stage 2 visited more than 6 times". The Verifier gets the same stop rule but one call per visit.
Vivado builds are reused when the sources are unchanged and the earlier build went far enough.

### What a role is told (brief 411)

What fails a gate has to be in the message of the role that mends it. Two rules, in `agent/core/cut.py`, where every limit is set once with its reason:

- **A list of findings is never cut inside a finding.** One finding is one entry. Whole entries go in up to 20,000 bytes, then one line, `[N more not shown: <ids or
  places>]`, and those come first in that role's next message.
- **A log, or one very long message, may be cut**, but its failing lines are kept (the first ones, when there are many) and the text says how many characters are gone.

`agent/graph/told.py` holds the route of every gate (`ROUTES`: which role is told, and how) and keeps the record:

| Where | What |
|---|---|
| `<run>/role_messages.jsonl` | the run's own part of each message: failing lines, repair note, gate output, customer statements owed; never the prompt text around it |
| `told_cut` in `routing_events.jsonl` | a cut lost something: the role, the stage, which part, and what the text said about it |
| `not_told` in `routing_events.jsonl` | a failing line routed to this stage was in no message of the visit |
| `told` in `summary.json` | `not_told` (lines), `messages_cut`, and `told_errors`: faults of the count itself, with which a `not_told` of 0 proves nothing |

The events change nothing in the run. A finding counts as sent (`delivered`) when it was in the message a role was given, not when the gate queued it.

What it does not do: it says that the text was in the request, not that the model acted on it. It compares words: a line such as "lint not passing" counts as told when
the message has the `[lint]` entry; a line that names failing tests counts only when the message names each of them, so the repair message lists
every failing test before the log. Files that a tool writes and a role opens itself are outside it. The closure controller (`--closure on`) writes its own stage 6
requests, which are not in the record.

### A check that did not run (brief 412)

A simulation can be stopped before it starts: the source scan refuses the bench, `build.yaml` is refused, the bench does not import, the model does not load. The earlier
results (`build/verif/sim/`) are then removed and `build/verif/sim_not_run.json` holds the reason until a simulation starts. The stage fails with
`simulate: did not run: <reason>`, and the verification gate says the same in place of an earlier visit's tests. A build that is stopped before it starts keeps its
reports on disk (a build of the same sources reuses them), but its gates record says `not_built` and has no stages, so no stage gate passes on them. `mutate`, `formal`,
the standards check and the bring-up also remove their earlier record before anything can refuse them. A `simulate` call that is only wrong in its arguments
leaves the results alone: the design's files did not change.

### Documentation and resume (brief 68 parts C and D)

- `python -m agent document <run-dir>` runs the DOC step on a finished run (from its `summary.json`); `--replay
  <doc_calls.jsonl>` replays recorded Designer replies. What the code owns and what the Designer writes:
  [documentation_standard.md](documentation_standard.md#agent-produced-designs).
- `python -m agent resume <design-dir> ["<change request>"]` picks up older work from its handover
  (`agent/graph/pickup.py`). It reads `AGENT.md`, runs `flow.handover.freshness(deep=True)` and refuses a handover with
  errors. It then enters the graph at the earliest of: the change request's stage (keyword classes, earliest match;
  `--kind` overrides; goal classes area, latency, retarget, fmax, power, language and mapping since brief 149; a request that
  matches none is a question, `resume` exits 2 and stage 0 is no longer a silent default; a request enters at stage 3 as constraints-only when every word of it is about constraints, and an unknown word or a new
  clock period means the RTL; a plain new clock frequency is still the fmax class, stage 3; words on what must
  stay, "do not change the RTL", do not count as a change, brief 477), the stage of every changed file and stale record, stage 3 when the recorded builds used another
  Vivado release or the build ID changed, and the first stage not yet passed (`--from-stage N` overrides the rule;
  `--dry-run` only reports). Every later stage runs again, so stale evidence is re-run, never trusted. The design is
  copied into a new run (renderings and `build/` left out, its old path rewritten in `build.yaml` and the test plan), the
  architecture approval is carried when the entry is after stage 1, and the change goes to the owning role as the owner's
  note and, for stage-2 roles, as a repair reason. Only designs in the agent's layout (`spec.md` and `spec.yaml`) can be
  resumed. A changed knowledge-bank pin is reported, not re-run. The minimal stage entry is the initial graph state
  (`stage`, `owners`, `note`, `note_role`, `resumed_from`); brief 62B's closure loop should reuse it.
- **The request is told until the entry stage passes (brief 477).** If the entry stage's gate fails, each further visit to that stage carries the change request
  again beside the gate's findings. Once the stage has passed it is not repeated, and later stages do not get it. An edit note, a spec return or an
  architecture change keeps its own note, which leads where the two differ.
- **Which files count as added since the handover (brief 477).** The handover lists the files a reader needs, not all of them. A file it does not list
  counts as added only when the run's last snapshot (`snapshots.json`) does not hold it with the same content; without a snapshot, only an empty
  `__init__.py` is let through. The Navigator's Start page offers this command for any finished run, with the dry run shown as the plan
  ([navigator/README.md](../navigator/README.md#change-a-finished-design-brief-477)).
- **`resume` straight on a design a run left behind (brief 273).** A run that ends at or after stage 2 writes `handover.yaml`
  itself. With `--docs on` the DOC step writes it, with the Designer's prose. With `--docs off`, or when the DOC step ended
  without one, the graph's last node writes a **partial** handover from code alone (`document.partial_handover`): same
  schema, same code-owned fields (gates, evidence, files, commands, clocks from the records), and every prose field the Designer
  would have written is an explicit "not written" (title and summary say so, `interfaces` holds one entry saying so, parameter
  ranges are marked, a `prose` gap is added). No number is invented. The top-level `partial` block (`reason`, `missing`) marks
  such a file; the README says so, and `resume` prints it as `partial_handover` in its report. A handover that exists is never
  replaced. `python -m agent document <run-dir>` writes the prose afterwards (it needs a model). A run that never reached stage
  2 writes no handover (nothing to resume from). The failure of the fallback is recorded in the run's `handover_partial.json`.
- `resume` takes `--skill-routing off|router` (and `--router-model`, `--router-k`), the same options and default (`off`) as
  `run`. The option used is in the resumed run's `config.json` (`skill_routing`) and in `resume.json` (`settings.skill_routing`).
  Unlike a fresh run, `resume` does not take the earlier run's value: say it again if the change should be routed.
- **Attachments to a change request (brief 275).** `resume <design> "<change>" --attach FILE` (repeatable) copies each file into the run's
  `docs/change_inputs/` and ends the request with the paths, so the roles are told where to read. Every role (Clarifier, Modeller, Verifier, Designer)
  may read that folder and none may write it (`agent/graph/roles.py`, `CHANGE_INPUTS_DIR`). Before this, only the Designer could read a diff a request
  named under `docs/notes/`, because the other three roles' read lists name only their own inputs (seen in brief 272, run 2).
  Nothing outside the design folder becomes readable: the file is copied by content (a symlink gives its target's bytes and no link), and the jail
  still resolves every path and refuses anything that leaves the design. A file under the design's `docs/notes/` that the request text names is attached
  the same way, with no flag; an RTL, model or test file named in the text is not (the Modeller and the Verifier work blind of the RTL). An explicit
  `--attach` is the user's choice and is not filtered: do not attach RTL where the blindness must hold. A file over 1 MB, a missing file or a directory is
  an error before the run starts. An older resume's attachments are removed first. `resume.json` lists them as `change_inputs`. A dry run attaches nothing.
- **`resume --name` (brief 280).** `resume <design-dir> "<change>" --name NAME` gives the design's name in the new run folder, as `run --name` does (the
  default is the design directory's name). `NAME` is checked at the start by the same rule as `run` (lower-case letters, digits and underscores); when it is
  given, the directory's own name is not checked, so a design in a folder with a bad name can be resumed without renaming the folder. `resume.json` records it
  as `settings.name`. A run resume (`resume <run-id>`) keeps the run's own name and refuses `--name` with exit status 2.
- `resume --no-shell` has the meaning it has for `run`: build, lint and simulate without the test shell (the subject is the USB-UART itself). A design
  that carries the no-shell marker, and a board with no UART, already imply it. `resume.json` records `settings.no_shell` (the flag) and
  `settings.no_shell_in_effect` (the flag, the marker or the board); the run's `config.json` has `no_shell`. Without the flag the setting is false (it is not
  taken from the earlier run's config, as for `--skill-routing`).
- **The handover checker and the run's own resource record (brief 275).** A number in the handover's free text must be in a cited record, a design file,
  a structured field or `numbers_allow`. It now also accepts a number that is a numeric field of a `run.json` the flow wrote for that run (the per-build
  resource record: wall time, Vivado peak RSS, scope peak memory) under the design's `build/` or in the run directory, for a handover the agent produced
  inside that run, cited or not: "peak memory 2079 MiB" is accepted when `scope_anon_peak_mib` is 2079. A `run.json` a role could write, text fields, and a
  number in no record are still refused.
- Design names are `[a-z0-9_]+`, checked at the start of `run` and of `resume` (a design directory): a name with capitals,
  spaces or hyphens exits 2 at once with a valid suggestion, rather than failing later in the DOC step.
- `python -m agent revise <design-dir> --goal "latency<=10clk" [--goal ...] [--retarget <part|board>] [--dry-run]` (brief 159,
  `agent/graph/revise.py`) takes goals as data (`agent/graph/goals.py`). The same `goals:` block of `spec.yaml` (a list of
  `{metric, op, bound, unit, name?, priority, source}`; metrics lut, ff, bram_tile, dsp, fmax_mhz, power_w, latency_clk; priority
  `must` or `should`) is read by the closure loop (a `must` goal wins over `budget:` and `clocks:`, and the reason says so; a
  `should` goal and a latency goal are listed only, because the loop judges no latency), by the latency loop (`agent latency
  --goal latency<=N clk`, or the design's own goal: the loop stops at the target) and by the trace matrix (each goal is a `performance`
  requirement `GOAL-<metric>[-<name>]` that a verification item must still trace to). The plan compares each new goal with the
  handover's committed measurements: a goal the fresh evidence already meets re-runs nothing (stale evidence counts as none; fmax is
  met only when the committed build was timed at that clock and met timing); otherwise area and latency enter at stage 1, fmax and
  power at 3. A retarget inside one device family enters at 3, to another family (or an unknown one) at 1. Whatever the handover
  already reports stale is added as for `resume`, and the entry is the earliest reason. `--dry-run` prints the plan (per goal the
  verdict and why, per stage kept or re-run, the goal vector before and after with a SHA-256 of each) and exits 0; a goal that cannot
  be read exits 2 with the form to write. A run starts through `resume`'s path with the goals (and, for a retarget, the new part in
  `spec.yaml` and `build.yaml`) written into the RUN's copy; the source design is never edited. Not built: per-stage input hashes.
  Measured on ten scripted changes: [results/159_typed_goals](../results/159_typed_goals/README.md).

## A tool server that does not start stops the run (brief 280)

The Claude Code arm (`--harness claude_code`) starts one tool server for each sub-agent call (`python -m agent.mcp_server`, run with the same Python as
the agent, `sys.executable`). The call's first stream event, the session init record, lists each server with a `status`. Before brief 280 a server with
status `failed` was only recorded: the role ran with no tools and the run went on (brief 278, run 1: five Clarifier visits and about 1.94 USD).

- **What happens now.** The stream is read while the call runs. As soon as the init record names a server whose status is not `connected` (`failed`,
  `pending` and `needs-auth` all count; the only server in the call is the agent's own and it is required), the call is ended (SIGTERM, then SIGKILL after
  5 s), nothing is added to the turn, token or cost meters, and the visit is not counted. The run stops with
  `stop: "harness fault: the tool server 'fda' did not start (status 'failed' ...). ... Likely cause: the Python that starts the server (<path>) cannot import
  'mcp' or 'agent' ..."` and exit status 5 (`EXIT_HARNESS_FAULT`; 2 is a usage error, 3 and 4 are the permission statuses).
- **Where it is recorded.** `summary.json` has `harness_fault` (the role, the server, its status, the interpreter, the call tag and the seconds; `null` for a
  run with no fault), `stop_detail.kind` is `harness_fault` with `visits_charged: 0`, and `claude_code_calls.jsonl` has a row with `harness_fault`, `turns: 0`.
  It is a fault of the harness, not a failure of the design: a report counts it apart from design failures.
- **What it does not do.** It does not retry, does not repair the environment and does not look at servers started by anything but the Claude Code arm (the
  Deep Agents arm runs its tools in the same process). A server that is still connecting and reports `pending` is dealt with below (brief 282). A run stopped this way is resumed with
  `python -m agent resume <run-id>` after the environment is fixed.
- **Before a run: `python -m agent doctor`.** It now also checks `tool_server_python` (a child process, started with the environment the server gets,
  imports `mcp` and `agent.mcp_server` with the interpreter that runs the agent; with `--no-probe` the modules are only located) and `venv_link`
  (a `.venv` in the checkout that is a link to nowhere, to itself or to a folder with no `bin/python` is reported as broken). Both are required checks.

### `pending`, and what an aborted call cost (brief 282)

- **What `pending` is.** In Claude Code 2.1.321 the CLI connects tool servers without blocking (its own default); a server it has not finished connecting
  when it writes the session init record is listed with status `pending`. The CLI writes **no later status event** for a server: the `system` events in its
  stream are `init`, `thinking_tokens`, `status` (compaction and permission mode, never a server) and `notification`, and the recorded real streams in the
  repo (`agent/tests/fixtures/cc_real_stream_haiku_clarify.jsonl`, `results/b100/agent/*/stream.jsonl`) hold one init event and nothing about a server
  afterwards. A server that is slow therefore cannot be told from one that never starts, so `pending` stays a harness fault by default. None was seen in
  the 119 recorded inits (every server `connected`); the fault message now says so plainly.
- **The message for `pending`** names the CLI version, says the CLI sends no later status, and gives the hint: re-run, check `python -m agent doctor`, report the
  version, or start the run with `--allow-mcp-pending`.
- **`--allow-mcp-pending`** (`Config.allow_mcp_pending`, saved in `config.json`, so `resume` keeps it; off by default) lets a server with status `pending` through.
  The model then finds out from its own tool calls whether the server is up. `failed`, `needs-auth`, `disabled` and any other status still stop the run. The
  CLI's own switch for connecting before the init record (`MCP_CONNECTION_NONBLOCKING=0`, named in the 2.1.321 binary) is not used: its effect on the init
  status was not observed, as no live call was made.
- **What an aborted call cost.** A call ended at the init record has usually produced no usage. When the stream file holds a usage or result event before
  the abort, `claude_code_calls.jsonl` and `summary.json`'s `harness_fault` carry it as `aborted: true` and `aborted_usage`: `tokens` (the result event's
  run total, else the assistant events' own usage), `plan_cost_estimate_usd` (Claude Code's own estimate, which needs a result event; the arm computes no
  cost from tokens), and `source` (`result`, `assistant` or null). When no usage event came first, `tokens` and `plan_cost_estimate_usd` are `null`
  (never 0) and `why_null` says why. The visit stays uncharged: the turn, token and cost meters and the visit count are not touched, so a run's totals
  still miss this cost; read it from `aborted_usage`.

## The record set of a live run (brief 280, `python -m agent records`)

`python -m agent records <run-dir> --out <dir> [--file PATH ...] [--files-from FILE]` writes what a results folder should keep so a reviewer can recompute
counts after the run folder is gone: `summary.json`, `resume.json` and `role_usage.jsonl` (copied), `tool_audit.jsonl` (the design's `build/audit.jsonl`,
one row per tool call with time, role, stage, tool, the path argument and the outcome `ok`, `refused` or `error`, and the rule for a refusal; no file
content and no other argument), `audit_counts.json` (role, then file, then `tool:outcome` counts, recomputed from those rows) and `records_manifest.json`
(the SHA-256 of each source, the filter, the number of calls and of rows kept). `--file` (repeatable) or `--files-from` keeps only the calls on the named
files: a path matches ignoring a leading `/` or `./`, and a bare name matches the last path element. It needs the access key, calls no model and writes only
under `--out`. Before pushing the folder, run the repo's prompt leak gate (`agent/tests/test_99_prompts.py`) as for any run record.

## The check suite (`flow/checks`, brief 71)

The Designer (and the closure loop) has one tool for design checks, `check(names, scope, level)`, over a registry:
`lint`, `standards`, `resets`, `cdc`, `methodology`, `drc`, `exceptions`, `io`, `clocking`, `dsp_ram_mapping`,
`control_sets`, `fsm`, `axi`, `axi_profile`, `gt_plan`, `doc`. It returns a digest (each check pass, fail, partial or not run with the
reason; each finding's rule, place, one-line fix and KB skill) and writes the full result to `build/checks/`. Source
checks run concurrently; reports a build did not write are made in one Vivado session on the stage's checkpoint. The
sign-off gates call the same registry: `post_synth_resets_clean` (builds with the reset scan) and the DOC gate. The
older tools (`lint`, `gates`, `check_constraints`, `report_digest`) stay, because the graph's gates and the recorded runs
call them. The Designer also gets `gt_plan` at stages 1 to 3. Details: [check_suite.md](check_suite.md).

**AXI4-Lite interface profile (brief 73).** A design with an AXI4-Lite register block states one profile in `spec.yaml`:
`interfaces: {axi_lite_profile: house | amd_compatible | strict}`, optionally with `blocks:` (a profile and single
settings per register map) and `amd_ip_acknowledged:`. The Clarifier's prompt says when to choose each (`amd_compatible`
when software already written for AMD IP will drive the block, `strict` for bring-up, safety or verification-heavy work,
`house` otherwise); `spec_schema.validate` refuses a bad section; the Designer's `axi_profile` check regenerates each
generated block under that profile and compares it with the file, so a block cannot claim a profile and behave as
another. The profiles, their settings and costs: [hwsw.md](hwsw.md#interface-profiles-brief-73).

## Report gates (brief 209a)

The report checks of brief 204a feed the stage machine. After each synthesis build of stages 2, 3 and 4 the graph reads the post-synthesis
reports (`flow.checks` `logic_levels`, `control_sets`, `synth_log`; no Vivado session): a blocking RPT-LL-02 (a setup path fails even with no net delay,
so the design cannot close at its clock), RPT-CS-02 (control sets above 15 % of capacity) or RPT-LOG-03 (a generic the build sets that the top lacks) fails
the `report_gates` gate. The failure goes to the Designer with the finding's text and one-line fix, plus the advisories of the same checks
(RPT-LL-01 and the rest, which never block). Stage 2 is where the first synthesis build exists, so a design that cannot close is caught there, before the
constraints, implementation and timing-closure stages spend their visits. A build that wrote no synthesis timing report is not judged, and a waived finding does not block.
Tests: `agent/tests/test_209a_report_gates.py`, on the recorded c15 report of brief 204a.

## Which end of a row is on the left (brief 356)

A board's digits, LEDs and switches are numbered, and nothing in a pin list says which number is on the left. `boards/<board>/board.yaml` states it under `left_to_right`, with the
manual's page or figure, and `left_to_right_note` (`agent/core/boards.py`) turns it into a short text that `run_role` adds to the request of every role: the Clarifier, the Modeller,
the Verifier and the Designer, at every stage and in repairs. Words such as left, right or first character then mean those positions, unless the request says otherwise. For a row whose
order no manual gives, the text says so and that it is a question for the customer. Records: [results/356_three_causes/b](../results/356_three_causes/b/README.md).

## Boards with no UART: the JTAG register bus (brief 209a)

`flow/host_transport.py` chooses how the host reaches the design from the board file: `uart` (a `uart:` block in board.yaml; the test shell is built in) or
`jtag_bus` (`host_access` names the BSCANE2 USER4 register bus and there is no `uart:` block: the KR260). For `jtag_bus` the run is built without the test
shell (`.no_shell` is set by the board, so `--no-shell` is not needed), the Designer and Verifier are told the register port and the common map
(ID 0x000, BUILD 0x004 = USR_ACCESS, SCRATCH 0x008; the design's registers from 0x010), and the stage-9 bring-up files differ:

| | `uart` | `jtag_bus` |
|---|---|---|
| host files | `tests/test_*_hw.py` (pytest over the shell), `hw_checks.py` `CAPTURES` (ILA) | `hw_checks.py` with `DESIGN_ID`, `make_mock()`, `run(bus)` |
| builds | base and ILA | base only (no ILA) |
| CI check | none: the board is needed | every check against the mock bus (`gates(kind=bringup_ready)` and the graph run `flow.host_transport.run_mock` in the sandbox) |
| `flow/bringup.py` | power_ok, discover, program_base, uart_tests, program_ila, ila_captures, still_alive | discover (needs `--cable-serial`), program_base, bus_checks, still_alive |

`ip_lib/jtag_regs` holds the bus (`jtag_bus.sv` from designs/b58a_trigger, unchanged) and the common map. The real bus, `host_transport.VivadoBus`, runs
`designs/b58a_trigger/host/jtag_regs.tcl` in a Vivado hardware-manager child; it needs the board and is never used in CI.
Tests: `flow/tests/test_209a_jtag_bringup.py`.

### Soak mode (brief 259, `--soak on`, off by default)

A short bring-up check cannot reach a counter that wraps after 2^32 pushes (a 100 MHz board gets there in minutes; simulation never does). With `--soak on`,
stage 9 also writes, with no model call (`flow/soak_gen.py`, `run.write_soak`), `soak/` next to the design's `rtl/`: `soak_wrap.sv` (an LFSR-class stimulus
generator, xorshift64, drawing register operations from a 16-slot table; a 32-bit signature register that folds every value the design returns; registers at
0x800 for seed, count, start, status, signature, a checkpoint latch and a table identity), the design's top with the wrapper between the register bus and the core
(module `<top>_soak`; the design's own top is untouched), `ops.json` (the table and the default seeds), `host_soak.py` and `SOAK.md`, and a `SOAK` section in
`BRINGUP.md`. The table comes from `spec.yaml` `registers.map` (never the common map's ID or BUILD, never a reserved bit, a self-clearing bit only rarely) or
from a `soak:` stanza in the spec; `soak/status.json` says why nothing was written (a UART board, a top the generator does not understand, a map with nothing
to write or read). `flow/soak.py` is the host half: the same operation stream and signature in Python, `run_soak` (N seeds, a checkpoint while the run goes, a
re-run of a mismatching seed, `triage` into design bug, reference fault, board fault or unresolved) and `directed_test` (a replayable test written from a
seed). Prefer an independent reference (the spec-test reference, or plain Python) over the design's own `model.py`. Worked example, tests and limits:
[results/259_soak_mode](../results/259_soak_mode/README.md). Tests: `flow/tests/test_259_soak.py`, `flow/tests/test_259_soak_rtl.py`, `agent/tests/test_259_soak_stage.py`.

## Constraints complete before synthesis (brief 230)

`flow/known_constraints.py` gives every top port one class (clock, forwarded clock, transceiver reference clock, transceiver serial pad, reset, slow or `async: true`, timed input, timed output) from the RTL, `spec.yaml` and the board file, and
`check_constraints` reports a port nothing covers as `FDA-CON-14`; the `build` tool then does not start Vivado (nothing is synthesised) until it is resolved. The flow writes what it already knows into `<build>/known_pre.xdc` (the BSCANE2 and
USR_ACCESSE2 clocks, the board's transceiver reference clock pins and frequency; read before the design's XDC) and `<build>/known_post.xdc` (a 0 ns placeholder delay and a false path for each board `slow_ports` or spec `async: true` port the design
does not constrain; read after it); after a failed post-synthesis gate the `gates` output names each unconstrained endpoint's class and the line to add. `FDA_KNOWN_XDC=0` turns all of it off. Port classes, hard blocks, who writes which constraint,
what a user could get wrong and the measurements: [docs/constraints_complete.md](constraints_complete.md). A port the spec calls slow that is really timed has its failure hidden by the false path: give `async: true` a `reason:`.

## Repair feedback arms (brief 213: `--harness-arm H1,R1,R2,R3`; all off by default)

Three opt-in features of the stage-2 repair loop (`agent/graph/feedback.py`, `flow/divergence.py`, `flow/lockstep.py`, `flow/regrade.py`, `flow/model_record.py`).
They add no prompt text: the text is generated from evidence and placed in the existing repair-reason slots, so no prompt golden or pin changed.

- **R1, first failing check.** When the simulate gate fails on an assertion, the harness re-runs the design's own bench once with a snapshot hook that stops at the first
  failing cocotb test and writes the last 24 clock cycles of the top level's signals, the model's last 40 calls (`step`, `read_reg`, `write_reg`) with simulator times, the
  assertion and the bench source line. The Designer's reason carries the check, the signals it names (RTL values per cycle beside the model's value), the transaction in
  flight and the driver cone of the first wrong signal, in place of the raw log tail. The cone is a textual RTL dataflow walk (assignments, case labels, `if` guards,
  depth 2), not a netlist; the digest says so. It states the divergence between two artefacts and does not assume the model or the bench is right.
  Limit: the cycle table is the RTL's own clock cycles; whether the model's output for a name is aligned with the RTL is not checked (a model with latency differs by design).
- **R2, failure ledger.** Each failed stage-2 visit adds an entry (gates, finding, first failing check, files whose contents changed since the previous gate evaluation) to
  the run state (`ledger`), the run record (`repair_feedback`, routing events `ledger_entry`) and the stop detail; a repair visit is shown the earlier entries (not the
  current one), and, after three consecutive visits with the same failure signature, told to check whether the failing check contradicts the request or a design standard.
- **R3, fresh-stimulus regrade.** The simulate tool records the bench's calls to `Model`; after stage 2 would pass, `flow/regrade.py` replays the recorded stimulus in lock
  step against the RTL (calibration) and, only if that agrees, drives new seeded sequences (values from the bench's own pool plus random and neighbour values, bursts and
  holds, back-pressure on ready-like inputs, resets mid-stream; seed recorded). Statuses: `not_applicable` (the bench drove the model through `read_reg`/`write_reg` or
  stepped with no inputs), `not_calibrated`, `pass`, `fail` (with a first-divergence digest), `error`. `flow/regrade.py BLOCKS` is False at every level: it reports and
  never fails a gate (see `reports/213_repair_feedback_report.md` for the evidence).
- **R1 on a simulator stop (brief 217, item 0).** When the first failure is the simulator ending during a test (cocotb's "Simulator shut down prematurely", no assertion),
  the digest says so and gives what the snapshot knows: when the test began and the run ended, whether the clock had a rising edge after the test began (the snapshot's sampler
  is restarted for each test, because cocotb cancels the tasks a test started when it ends), any `$finish`, `$fatal` or `$stop` in the RTL, and warnings or errors logged
  during the test. Brief 213's run 3 showed the cause this finds: a bench that started the clock inside its first test only. The ledger line and the evidence key carry the
  fact (`no clock edge`), not the cocotb phrase.
- **R4, repair memory (brief 217).** `--harness-arm ...,R4`. When a repair visit turns a failing stage-2 gate into a pass, the harness writes a repair record to the run's
  `repair_memory/records` (trigger = gate, finding id, signature class and the first error line; mechanism from the evidence; the files changed and a bounded diff; the gates that
  passed; design family; run id; `provenance: agent-repair`, never `produced_by: human`). On a later repair visit it computes the evidence keys of the failure being sent back
  (`agent/graph/repair_memory.py`: Verilator warning code with whether the finding is in a source the design was handed or in its own, rule ids such as `FDA-CON-8` and
  `STD-CDC-01`, the exception class or `SIM-STOP`, the verification check) and gives the owning role at most three records whose trigger equals a key on all three fields, from the
  knowledge bank's `repairs/`, the folder `FDA_REPAIR_RECORDS` (an unmerged batch) and the run's own staging. Exact match only: no text similarity, no match on the id alone. The
  keys, the size of the pool and the records offered are written to `repair_memory/retrievals.jsonl` and a routing event, also when nothing matched. A failed simulate is keyed
  only when the first-failing-check digest (R1) ran. Off by default; no prompt text changed. Evidence: `results/217_repair_memory/`.
- **The check suite over MCP (brief 217).** `python -m agent.mcp_server.checks --design <folder>` serves `check`, `lint`, `check_constraints`, `report_digest`, `list_files`,
  `read_file` and `list_checks` (what each check stands for) on a copy of the folder, with no write tools; `--skills <bank>` adds `skills_markdown` (the bank's skills as Markdown;
  private content, off by default).

## Services: any combination of requirements, design and verification (brief 261, `--services`)

The three sub-agent groups are three services, and a run takes any subset of them. `--services req,design,verif` is the default and today's behaviour. A service that is off takes a **given artefact**, which is locked for the whole run exactly as a spec return locks a kept file (`agent/graph/services.py`, enforced in `RoleJail.resolve`, so every role and both harnesses are refused). The lock never lapses; a new file under a locked folder is refused as well as an edit.

| Service off | You supply | What the run does with it |
|---|---|---|
| `req` (requirements capture) | `--given-spec FILE` (`spec.md` or `spec.yaml`) | Frozen. No interview is held. A `spec.yaml` skips stage 0; a `spec.md` is structured once by the Clarifier and then frozen. An open question the spec leaves is written as a `spec_gap` finding, never asked and never edited. |
| `design` | `--given-rtl DIR` (`.sv`/`.v` or `.vhd`, one language; read from the files) | Copied to `rtl/` and locked. Stage 1 writes `ARCHITECTURE.md` from the files' module (entity) declarations: nothing is designed. A failure is a finding, never a repair. The run ends after stage 2 (`--stop-after 2` is required). |
| `verif` | `--given-tests DIR` (a cocotb, SystemVerilog or VHDL bench; an explicitly empty folder is allowed) | Copied to `tests/` and locked (with `verif/` and `model.py`). Run as the verification gate. Output is labelled `unverified` (an empty folder) or `thinly verified: k of N requirements exercised` (k counts the requirement ids a given test file cites, or `tests/covers.yaml` lists; a claim by the tests' author, not coverage). The label is on the stage map, the run page and `summary.json`. |

A disabled service without its artefact is refused with a plain reason; so is an artefact given for a service that is on, a symbolic link, a file of another kind, mixed languages and a language that disagrees with `--hdl`. All three off is accepted when all three artefacts are given (a run of the given spec, RTL and tests). Any run with a service off is **simulation only** (no Vivado); the build stages need constraints and build files that the design role writes, so they are not part of this version.

### Verify existing RTL (`--services req,verif --given-rtl DIR`)

Stage 0 (requirements, with the interview and the readiness gate when asked) and stage 2 (the Modeller and the Verifier write the blind model and the bench from the specification alone, as always) run. The Designer never runs. The Verifier stays blind to the RTL: a test derived from the code confirms the code's bugs. Behaviour comes only from the specification and the interview; the port list, widths and top name may be read from the files' declarations (`flow/sva_req.py` `rtl_modules()` for SystemVerilog, `flow/vhdl.py` `entity_ports()` for VHDL), and nothing of a body is read.

A failing check is triaged, once per failing test, as `rtl_bug`, `test_fault` or `spec_gap` (`agent.graph.services.triage`: the specification, the bench's checks and the failure message; the RTL is never an input). A suspected `rtl_bug` gets a second, independent reading that is not shown the first answer; it stays `rtl_bug` only if both agree, becomes `test_fault` if the second says so, and `spec_gap` otherwise. A `test_fault` goes back to the Verifier (at most twice, then it is reported as it stands). The rest are written to `build/findings/findings.json` and `FINDINGS.md`: per finding the requirement, the failing test, a replay command (simulation only), the verdict, the two readings and the evidence. A lint or elaboration failure of the given RTL is a finding of kind `lint` or `build`. The run ends with the stop reason `findings: ...` (a clean stop, exit status 0). `summary.json` has a `services` block: the given files, the number edited by the run (the headline, expected 0), the writes the jail refused, the verification label and the findings' counts.

What a user could get wrong: a spec gap found by the triage is a finding; the spec-return pause (`--spec-return on`) is not wired to it in this version, so the question is not asked. The given RTL's coding style (the standards gate) is recorded, not enforced. `--no-shell` is passed by the Navigator for a given block.

Measured on three small designs with planted bugs: [results/261_rtl_given](../results/261_rtl_given/README.md).

### Navigator

The Start page offers "Build from a spec", "Verify existing RTL" (requirements and verification on, design off), "Choose services" (three switches) and the managed-project change. Each switch that is off shows a chooser for its artefact (a list built from `inputs/`, never a typed path), a line saying what you supply and what happens, a live line of what the run will do, and a disabled Start button with the reason while a required artefact is missing. The command is built in `navigator/runctl.py` from fields looked up in those lists. The stage map shows a skipped service as `given (locked)`, with the verification label and the findings' counts.

## Two sheets for the person who asked (brief 461, `--customer-pages on`, off by default)

Before the build a page of requirement lines, each with the customer's words, its check and what the check must catch, for a signature; after stage 2 each line is broken on purpose in a
copy, and a second page says whether the design's own bench noticed. One extra graph node after `review`; not a gate. `--claims on` (brief 492, off by default) cuts a sentence with several
claims into linked statements and holds the agent's own choices against the customer's words. [customer_pages.md](customer_pages.md).

## Short questions with choices (brief 487, `--ask-form choices`, off by default)

The interview puts at most eight short questions with choices, "None of these" and "Don't care", then at most three after reading the answers; the rest it settles
itself and lists as its own choice. For a person, the Navigator and the simulated customer alike. [ask_form.md](ask_form.md).

## A second read of the request (brief 390, `--judge on`, off by default)

Once the design's tests pass, a fresh context reads the request against the RTL; whenever the bench has run, another reads it against the agent's tests. A statement read as
not followed becomes a test by the Verifier, a limit the bench invented goes back to the Verifier, the rest goes to the person. Neither read passes or fails anything.
No live run yet; details and limits: [judge.md](judge.md).

The other parts of the independent check (what a statement names must exist, a bench that cannot fail, waiting for answers, the requirements record, the
cross-check profiles) are in [independent_check.md](independent_check.md); each is on by default and `--switch-off NAME` takes one out.

The simulated customer of an oracle interview is asked once more when its quote is not in its file, and a still refused answer is recorded as
that (`--customer as_before` takes this out; `--customer partial` is off by default). Every run lists and counts the high-risk questions that rest
on an assumption: [simulated_customer.md](simulated_customer.md).

## Hierarchical design and verification (brief 382, `--hier on`, off by default)

With `--hier on` stage 1 also writes `contracts.yaml` (signals, handshake, reset values, stalling, ordering and error behaviour of every interface; the requirements of every
block), which code checks before any RTL exists. In stage 2 a fourth author writes a bench for each block from the contract alone, each block must pass its bench before the
whole design is simulated, and protocol monitors generated from the contracts watch every simulation. A broken rule names its owner. It needs all three services,
SystemVerilog and `--concurrency off`. The method, what it does not check and what was measured: [hier_method.md](hier_method.md).

## Separation (`agent/graph/roles.py`)

| Sub-agent | Reads | Writes |
|---|---|---|
| Clarifier (key `clarify`) | spec.md | spec.yaml |
| Modeller (key `model`) | spec.yaml only | model.py |
| Verifier (key `tests`) | spec.yaml, model.py, its own tests | tests/, verif/ |
| Designer (key `rtl`), in every later stage | the design, `@shell/` (read-only) | RTL, build.yaml, XDC, probes, notes |

The Modeller and the Verifier run on an in-memory file backend that holds only their inputs (so `ls`, `grep`
and `glob` cannot reach anything else); the graph copies their outputs in through the role jail. The hidden full
spec is outside every design directory and is read only by the spec oracle. `agent/tests/test_roles.py` and
`test_episode.py` check each sub-agent's inputs.

## Interview (`agent/graph/interview.py`)

Stage 0 asks the open questions in `spec.yaml` one at a time, each with a proposed default and its reason:
`--interview on` asks the human (a LangGraph interrupt), `oracle` asks the spec oracle (it answers only with a
verbatim quote from the hidden spec, otherwise "not specified" and the default stands), `off` takes every default.
The record (asked / answered / defaulted, by whom) goes into `spec.yaml` `resolved_questions`, the stage 0 review
page and `summary.json`.

**The answers are kept by the harness (brief 440, switch `answers_kept`, on by default; `--switch-off answers_kept` gives the behaviour before it).**
`spec.yaml` is written whole by the Clarifier on every visit, and a later write dropped `resolved_questions` in the live checks: the register-map
question was asked again, and the Modeller, the Verifier and the Designer read a specification without most answers. Now
(`agent/graph/answers_kept.py`):

- every interview's questions are written to `<run>/answers_kept.json`, outside the design directory, where no role can write;
- at the clarify gate, after every write of `spec.yaml`, an answer that is missing, changed or repeated in `resolved_questions` is put back once, as
  recorded (routing event `answers_put_back`), and the answered register map is applied again to `registers.map`. A default that nobody answered is
  **not** put back: it behaves as before the mend (the harness may ask it again);
- a question the customer has answered (or whose default the user accepted on the record) is not put to the customer again: the interview takes the
  recorded answer. A question in other words is a new question;
- the readiness rounds (`--readiness on`) and a spec return amend requirement rows only; their answers are not added to the record.

Known limit (`--interview on` only, not mended): a kept answer cannot be changed by the person later in the run, and if the process is killed after
`answers_kept.json` is written and before the checkpoint, the re-run does not pause again for the kept questions, so replies replayed in order can shift
to the questions that are still asked.

**The note to the roles (brief 444, `--answers-note on`, off by default).** With it, the request of the Clarifier, the Modeller, the Verifier and the
Designer ends with the customer's request (`spec.md`) and every answered question with its answer, word for word, from the record. Defaults are not in it:
they are not the customer's words. It is off because it changes what the Modeller and the Verifier are given (they have never had the customer's text).
It needs the record, so with `--switch-off answers_kept` it adds nothing. Off, every role's request is what it was before brief 440.

Not given the note: the spec oracle, the judge's readers and the independent check (each is given one statement and nothing else, on purpose) and the
firmware writer. What it does not do: it does not detect a line of the specification that contradicts an answer. Replay over kept runs, without a
model: `tools/answers_kept_replay.py`; tests `agent/tests/test_440_answers_kept.py`. In the one live run
so far the Clarifier dropped no answer, so the putting back has not been seen live.

**New-protocol intake (brief 190).** When the request names an exchange or messaging protocol (market data, order entry, a feed handler, a binary
wire format, sequence numbers, a datagram feed, or ITCH, OUCH, FIX or SBE in capitals; a bare "protocol" or "framing" does not count), the harness adds
six standing questions the spec has not already asked, each with a default and the reason for it (`ensure_protocol_questions`, run beside the
register-map question): how a session is set up and ended; how messages are delimited; how each field is encoded (width, byte order, signedness,
scale); the largest message and packet; how sequence numbers behave; what happens on a gap, duplicate or overlap. The defaults are the smallest
checkable choice (one established session, a length prefix, big-endian unsigned fields listed in a byte map, per-packet numbering from 1, drop duplicates
and stop and flag on a gap). The byte map and a golden model come before any RTL. The interview's limit of twelve questions still applies, so on a request
that already has many open questions the later intake questions are defaulted and the record says "limit". The question text is in
`agent/graph/interview.py`, in public code and not in the pinned private prompts (the register-map question's text is a private prompt); it names no protocol by brand. Moving it to the private prompt set is a planner decision (it needs a pin change). The idea of asking these six first is
from Edwards 2026, ch 7; the wording, defaults and reasons are ours.

### How spec.yaml is read (`flow/spec_read.py`, brief 413)

The Clarifier's prompt gives no shape for `reset`, `clocks` and `ports`, and kept specs spell them in several ways. One module reads them for the whole flow.

| field | spellings accepted |
|---|---|
| reset port | `reset.port`, `reset.name` or `reset.signal`; a plain string (`reset: rst_n`); the first entry of a list; or no entry, and an input in `ports` whose name says reset. A name that is an input in `ports` wins over one that is not |
| reset level | `polarity`, `active`, `active_level` or `level`: "active low", `active_low`, `active-low`, `low`, `0`, "negative", with or without words after it, and the same for high. With none written, the port's name decides (`rst_n`, `CPU_RESETN`); else active high, marked as not stated |
| no reset | `none`, `n/a`, `no`, `-`, `null`, an empty entry, `{port: none}`, `{name: none}`, or `model: reprogram` with no port |
| port direction | `direction` or `dir`: `input` or `in`, `output` or `out`, `inout`, and `internal` (also `internal_input` and the like) for a signal that is not a port of the top |
| clock port | `port`, else `name` |
| clock frequency | `freq_mhz`, `frequency_mhz`, `mhz`, `freq_hz`, `frequency_hz`, `hz`; `frequency` or `freq` with its unit ("100 MHz"); `period_ns`, or `period` with its unit. A number with no unit under `frequency` is not read |
| register offset | `offset`, `address` or `addr` in an entry of `registers.map` |

The reset reads as `input`, `none` or `unclear`. It is unclear when the spec names a reset and lists no input for it, or when only the request names one.
"This design has no reset input" is asked only for `none`; for `unclear` the question says what the spec and the request do say. A question that the flow
adds because of a word in the request quotes the word, or begins with "if"; it does not state what the word means. A test fails when a new place takes the port or the level out of `reset` without this module.

## Requirements strictness (`agent/graph/requirements.py`, brief 210)

`--interview` says who answers a question. `--requirements loose|standard|strict` says **what may be left unanswered**. Before brief 210 any
question, from a clock frequency to a register name, was settled by its default when nobody answered, and the defaults were recorded but
nobody had to read them.

**Risk class.** Every question gets one, by rules on its words (`classify`; the rule that set it is recorded with the question):

| Class | Meaning | Examples |
|---|---|---|
| `high` | changes behaviour, board safety or an interface others build against | a clock frequency or source, a pin or I/O standard, reset polarity and style, a protocol or handshake, a register map, a number format, a rate, delay or latency, what happens in a case the request left open |
| `medium` | changes size, speed or power, not what the design does (also any question no rule names) | resource budget, pipeline depth, buffer depth |
| `low` | cosmetic, or a choice of verification method | a name, a comment, an ordering |

The Clarifier may set `risk` (and `risk_reason`) on an open question in spec.yaml. The higher of its class and the rules' class counts: it can
raise a class, never lower one a rule set. Its prompt does not ask for one yet (prompts are pinned in the private knowledge repository, so a change
needs a pin), so today the rules decide. The rules are words, not understanding: a question phrased without any of them is `medium`, and
a `low` rule can be fooled by a name that is also a pin (the rules look for offsets, widths and pins first, but not for everything).

**Levels.**

| Level | `low` and `medium` question | `high` question |
|---|---|---|
| `loose` | defaulted and recorded | defaulted and recorded |
| `standard` | defaulted and recorded | answered, or waived; otherwise the run stops at clarify |
| `strict` | answered, or waived | answered, or waived |

A run that stops writes `REQUIREMENTS_NEEDED.md` in the design directory (each question, the default the agent would have used and why it
matters), keeps the question open in spec.yaml, builds nothing and **exits with status 3** (a usage error is 2, a crash is 1). To go on: put the answer in
the request and run again, use `--interview on`, or record a waiver.

**Waiver.** A recorded decision, not a default: the question (its id, words of it, or `*` with the class it covers), the value chosen (or "agent's
default accepted"), who, when and why. At the interview, "accept default" or `{waive: true, why: ...}` records one. For a non-interactive run
write `requirements_waivers.yaml` beside the request or in the design directory:

```yaml
waivers:
  - match: clk_sys                       # an id (q3), words of the question, or "*" with `risk: low`
    value: agent's default accepted      # or the value you choose
    who: <name>
    when: 2026-11-25
    why: the bench oscillator is fixed at 10 MHz
```

A waiver with a missing field, a date that is not YYYY-MM-DD or a reason under eight characters is not used; the problem is listed in
`REQUIREMENTS_NEEDED.md` and the run summary. Waivers and the level are written to `build/requirements/state.json`. `standard` lets a waiver settle a
`high` question: an explicit decision is not a silent default, so only the unanswered-and-unwaived case stops the run.

**Which level.** The command line wins; then a line `Requirements: strict` in the request, `requirements_strictness` in spec.yaml, or the design
package's `requirements` field in `package.yaml`; then the default. `production_secure` and the higher verification profiles
(`thorough`, `ip_release`, `high_dependability`) raise any result to at least `standard`. The default is `standard` with `--interview on` and `loose` otherwise,
and always `loose` for a run with `--hidden-spec` (every benchmark run), so earlier numbers stay comparable. Why: re-scoring the recorded runs
(`tools/requirements_rescore.py`, `results/210_requirements/rescore.md`) found a high-risk default in nearly every run, so `standard` as the default
for a run nobody answers would stop nearly all of them at clarify. Under `standard` or `strict` the oracle's "not specified" on a high question is a
stop, which is the honest result for a vague request.

**What each level can get wrong.**

- `loose` never stops, so a wrong default reaches the design. The handover and `REQUIREMENTS_REPORT.md` list every default with its class, and a pass on a
  requirement that rests on a default is marked; nothing obliges you to read them.
- `standard` decides by the class, and the class is by words. A question the rules call `medium` or `low` may matter to you (a `medium` "FIFO depth" can
  decide whether the design fits); read the assumptions list. The question limit (twelve) still applies: a high question dropped by the limit is
  unresolved, not defaulted.
- `strict` makes you answer or waive every question, including verification-method ones; a `*` waiver for the `low` class settles them in one line. A waiver is
  the user's word: it is recorded and shown, and it does not make the value right.
- A waiver that only says "accepted" is recorded as such. The record shows who and when, not whether they understood the choice.

**Assumptions you did not confirm.** In every level the handover (README.md, AGENT.md, `handover.yaml` `assumptions`) lists each point whose value
nobody confirmed (below), with its class and how it was settled, highest class first. A default that a named person accepted by a waiver is listed apart
(`accepted_defaults`). A handover from before brief 532 lists defaults and waivers together; one from before brief 210 has no list.

### Choices nobody confirmed (brief 532)

One count, made by code in `agent/graph/requirement_record.py` (`unconfirmed`). It is shown first by the Result page's headline (a run that ended `done`),
by the handover (`handover.yaml` `unconfirmed`, README.md, AGENT.md) and by the command line at the end of a run (on stderr; stdout stays the JSON
record), and it is the `unconfirmed` field of `summary.json`. It shows what you are told. It does not make a design more likely to be right, and it stops nothing.

| Question | Answer |
|---|---|
| What is counted | A point whose value is the agent's and that nobody accepted: taken as the default (this includes what the short form chose itself), or answered only in part |
| What is not counted | An answer, "don't care" included, and a default accepted by a waiver with a name. An answer may come from a simulated customer, so the words never say that you confirmed anything |
| A count of 0 | It does not say that nothing is missing: only points that were asked are counted. When no point was asked, nothing is said |
| No record, or one that cannot be read | "Not known", never 0 |
| Which record is read | The interview's rows in `summary.json`. `resolved_questions` of spec.yaml is added for a resumed run, and stands in when the interview holds no row. Otherwise it is not added: a role writes that file and may reword a point or mark it answered |
| A run from before this field | Counted from its questions in the same way |
| What is not in the count | Assumptions a role wrote into spec.yaml without asking, tolerances in the bench and readings a role chose (the requirements record, below, lists those). `REQUIREMENTS_REPORT.md` still lists waived defaults under its own "Assumptions you did not confirm" |
| A limit | A point that the short form lists as its own although the request's words settle it is counted, because it is recorded as a default |

**The requirements report (`flow/requirements_report.py`).** `REQUIREMENTS_REPORT.md` at the design root, linked from the README, has one row per
requirement: id, text, **where it came from** (a line of the request, an answered question, a default with its class, a waiver, or "unrecorded": the request or
the Clarifier's reading, which spec.yaml does not tell apart; a requirement may carry an explicit `origin`), the method(s), the evidence as links, and the
result: `pass`, `fail`, `pending` (the evidence does not exist yet, for example a board check before the visit) or `not shown` (below). For a test that passed, the page does not say `pass` but whether the test was
[shown to fail](traceability.md#what-a-passed-test-is-called) (brief 467). The first line says how many requirements were, how many only passed, and how many are pending or failed, and counts the passes that rest on a default you did not confirm. The agent's trace step rewrites it after every stage
from stage 2 on, and `build/requirements/report.json` holds the same data. After a board run,

```
python -m flow.requirements_report <design> [--hw <bring-up JSON>]
```

rebuilds the matrix from the design's `build/` evidence and turns the pending hardware rows into pass or fail from `build/bringup/<design>_bringup.json`
(or `--hw`), with no other edit (exit status 1 when a row failed). The handover is not regenerated by this: run `python -m agent document <run-dir>` or
`python -m flow.handover write <design>` again, or `doccheck --strict` will flag it as stale. The origin of a requirement is the customer's
statement it is linked to (`from: [CUST-nn]` in `spec.yaml`: the request, or the answer to a question). Without such a link it is found by matching its words against
the interview and the request, so it is a pointer, not proof. The "traced to a test" line of the strict level is the `unverified` list of the report: requirements no
test or check cites.

**`not shown` (brief 420).** The Verifier may name any gate of the flow as the analysis proof of a requirement, and the trace asks only that the gate passed. A timing
gate that passes says nothing about "the top module is named X". `flow/gate_scope.py` holds what each gate looks at. Where the statement is about something else, the row
says what the gate looks at and that it does not show the statement by itself. A requirement with no other proof reads `not shown`, not `pass`, and is a known gap of the
handover. A statement that only names the top module, its ports or its parameters is shown by the elaborated design, whose names the omission check of stage 2 keeps in
`build/requirements/names.json`; a value, a width, a pin or a file is not a name. This is the report's reading only: the trace, the gates and the stages do not change.
The match between a statement and a gate is by words and errs towards `not shown`.

**A fix against a requirement.** In brief 209a's live run the Designer met the report gate by pipelining a chain the request said must have no register, and
left the conflict for someone else. Now a blocking report finding whose fix would break a stated requirement is checked against spec.yaml
(`fix_conflicts`: pipelining against "no register", "combinational", "single cycle" and similar). At `standard` and `strict` the run stops, names the
conflict in `REQUIREMENTS_NEEDED.md` and exits with status 3, unless a waiver names the requirement (`requirement: REQ-08`); at `loose` it goes ahead, records the
conflict in `build/requirements/state.json` and the report marks that requirement `fail` with the reason, whether or not it was waived. The check is by the
requirement's words and covers the fixes of RPT-LL-02 and RPT-CS-02 only.

Tests: `agent/tests/test_210_requirements.py` (rules, levels, waivers, the stop and its exit status, the conflict on the recorded c15 report),
`flow/tests/test_210_requirements_report.py` (the report on t1_dimmer_counter's reference run: a pending row, a failed row, regeneration after the board).

### Readiness: stage 0 until the requirements are ready (brief 227)

`--requirements` says what may be left unanswered; `--readiness on` says when the agent is **satisfied** with the answers: the mechanical checks pass, two fresh readers predict the same
behaviour for the same probe set, no question is open, and the set is frozen (stages 1 onward read the frozen set). At the round or call limit, or with nobody to answer, the run stops
with `REQUIREMENTS_NEEDED.md` and exit status 3. The gate, the roles, the files, the measure and **what a user could get wrong** (confirming a default without reading it, a probe set too small to
find the ambiguity that matters, `within` against `after`, a vacuous property, an all-"OK" confirmation) are in [docs/requirements_readiness.md](requirements_readiness.md).

### Spec return: a requirement gap found later is a question, not a failure (brief 229, `--spec-return on`)

A gap in the requirements (a case none of them covers, two that conflict, a value the design needs that was never given) used to be repaired at the stage where it showed until the stage's
visit limit stopped the run. With `--spec-return on` any role at stages 1 to 9 may write **`GAP_REPORT.yaml`** in the design directory (a list; the roles are told so by a short note):

| Key | Meaning |
|---|---|
| `kind` | `not_covered`, `conflict` or `missing_value` |
| `ids` | the requirement ids concerned (a list, maybe empty) |
| `situation` | the case, conflict or value |
| `why_blocks` | why the design cannot proceed without an answer |
| `proposed` | the reading the role would choose (it becomes the question's default) |
| `evidence` | file and line, failing check or trace |

1. **A different reader confirms it.** A fresh-context checker (the `reqreview` purpose, no history of the raising role) reads the frozen requirements and the report. *Covered by REQ-x*: the claim is
   rejected, recorded (`build/requirements/spec_returns.json`), the role is told which requirement covers it, and the stage goes on as a normal repair. A checker reply that cannot be read, or that names a
   requirement that does not exist, also rejects the claim: a checker fault never opens the specification. A cause the tools found themselves (`classify` returning `spec`) goes straight to step 2.
2. **One question.** The question is built from the report with the proposed reading as the default and goes to the oracle (`--interview oracle`) or to `requirements_answers.yaml` (`G1: <answer>`).
3. **Amend and re-freeze.** The amender changes only the rows the answer settles; the set is checked (brief 227's consistency check, and a check that the answer does not change a row an *earlier* answer set)
   and frozen as a new version (`build/requirements/frozen.json`, `why` = the gap). A set that was never frozen is first frozen as version 1.
4. **Rewind only as far as needed.** Every design file that cites a changed requirement is found (architecture to stage 1, RTL, model, tests and assertions to stage 2, constraints to stage 3) and the run goes to
   the earliest of them. All other files are **locked** (hash in `locked_files.json`; a role's write to one is refused by the role jail, brief 256, and an edit made another way is flagged in the run record).
   **The lock lapses (brief 257)** once the stage the rewind went back to has passed its gate again (`specreturn.lapse_lock`, at the end of that visit): `locked_files.json` is renamed `locked_files.lapsed.json`,
   `lock` in `spec_returns.json` shows `active: false` with `lapsed_at_stage`, and a later failure that is not about the specification (a latency report, say) may edit those files. A new rewind locks again with
   its own keep list. Edits made while the lock held stay in `locked_edits_flagged`. A rewind to stage 0 lapses at the end of stage 1 (stage 0 does not reach this step). The repair roles are given a diff task ("REQ-02 was ... now ...; change these files"),
   not a rewrite. The tests that cite a changed requirement, or that exercise a module in the cone of an impacted module, are listed as the ones to re-run; the final gate still runs the whole regression once
   on the final RTL. Vivado: a build of the same sources is reused (`build_cache`), so a kept design re-synthesises only when a file it reads changed; incremental implementation is refused under the Basic
   licence (`Vivado 12-29181`, results/b100b), so place and route runs in full.
5. **Pause, never guess.** With nobody to answer, the run stops with `REQUIREMENTS_NEEDED.md` and exit status 3 and `python -m agent resume <run-id>` continues from the saved state once the answer is in
   `requirements_answers.yaml`. With `--requirements loose` the proposed reading is taken as a recorded, derived default (`derived: true`, never `validated_by_user`).
   **An answer may say the requirements stand as written (brief 257):** when the amender reads the answer and returns a change that is empty (and refuses nothing), the answer is accepted, not asked again. It is
   recorded as a rejected claim with verdict `answered_no_change` (`claims_rejected` counts it, `returns` does not), nothing is re-frozen or locked, the run does not rewind and goes on as it would have. An amender
   reply that cannot be read, or whose every change was refused, is still a conflict and the question is asked again.
6. **Limits.** `--spec-return-cap` (default 3) spec returns and `--spec-return-calls` (default 12) model calls per run, outside every stage's visit counter (`stages.visits_after_spec_return` gives the visit back).
   At the cap the stop reason is `requirements: still changing after 3 spec returns`, a requirements stop (exit status 3), never a stage failure.
7. **It is measured.** `summary.json` carries returns, gaps confirmed against claims rejected, the stage each was found at, and the files kept against rewritten and the tests re-run against kept. Each confirmed
   `paused` is the state at the end of the run; `pauses` (brief 257) counts the times it paused (a refused answer is a second pause), from `pause_log` in `spec_returns.json`, or from the events for a record that
   predates it; `lock_lapses` counts the lapsed locks. Each confirmed
   gap is also a candidate question for the requirements reviewer (`specreturn.checklist_candidates`): proposed only, never merged automatically.

What a user could get wrong: answering a gap question in a way that silently conflicts with an earlier answer (the check in step 3 refuses it and asks again, naming the earlier question); accepting the
default without reading it (the answer is then the role's own proposal, recorded `by default` when `--requirements loose`); expecting the rewind to be exact where files do not cite requirement ids (the
trace is the `req:` tags and ids written in the files, so an untagged file is kept, and a new requirement no file cites yet rewinds to the architecture); expecting a stage's earlier passes to count as final
evidence (they do not: the final gate runs everything once). Tests: `agent/tests/test_229_spec_return.py`, `agent/tests/test_257_spec_return_tidy.py` (no model).

**Planting a gap report to check the path live (brief 253, a test hook, off by default).** Set `FDA_SPEC_RETURN_PLANT=<file>` (a hand-written `GAP_REPORT.yaml`) and optionally
`FDA_SPEC_RETURN_PLANT_STAGE=<n>` (default 2): at the end of that stage the file is copied into the design directory once, unless the design already has a report. The record says so
(`planted` in `build/requirements/spec_returns.json` and in the `spec_return` block of `summary.json`; a routing event `spec_return_planted`), so a planted report is never counted as one a
role found. Test: `agent/tests/test_253_spec_return_plant.py`.

## The lab: instruments the agent can use (`hil/lab.py`, brief 221)

The agent knew the board (`boards/*/board.yaml`) but not the bench, so a check that a scope, counter or logic analyser would settle in seconds was skipped or
done indirectly. A **lab file** records the bench; the interview reads it and asks only about gaps; stage 9 picks, per requirement, the best method and writes the
instrument steps into `BRINGUP.md`; the requirements report shows the method on each row. Nothing here touches an instrument: the agent writes and **dry-runs**
the steps against mock instruments, and the owner runs every instrument script, one step at a time, as for every board command.

**The two files.** The owner's lab profile lives in the user's config folder, never in the repository (it describes a private bench):
`~/.config/fpga-force/lab.yaml`, or the file named by `FDA_LAB_FILE` (`none` means no profile; the test suite sets it so). `hil/lab.example.yaml` is the template,
seeded from the owner's bench. A design may carry its own `lab.yaml` (in the design directory or `package/`): its `connections` say which instrument channel
probes which pin for this design, and an instrument entry with the same `id` overrides the fields it states. Each instrument entry has: `kind`, make and
model, `onboarded`, `connection` (`usb`, `lan` with an address, or `none`), `control` (`scripted` with a `driver`, or `manual`: the owner types the reading),
`channels`, `capabilities` (what it can measure, with limits such as `max_hz` and `accuracy_ppm`) and `outputs` (what it could drive into a board: each with a limit, or
`never_by_script: true`). `python -m hil.lab [--design <dir>] [--usb]` shows the lab a design would see and checks the file; `--usb` runs `lsusb` (a listing) to say
which instruments are plugged in.

**The interview** (`agent/graph/lab_interview.py`) asks, in the spec's `open_questions` with a default and a reason like any other question:
`[lab:connect:<instrument>:<requirement>]`, once per onboarded instrument that could check a requirement stating a frequency or a level and is not recorded as
connected ("the 25 MHz clock on pin C3: the counter as an independent check beside the on-chip count? Answer `counter: A -> pin C3` or `not connected`", default
not connected, on-chip only); and, only to a person (`--interview on`) and only when there is no lab file at all, `[lab:record]` (default: no, on-chip measurement
only; a "no" is written to the design's `lab.yaml` so it is not asked again). Answers are recorded with who gave them in the design's `lab.yaml`. The tag makes the
requirement-risk rules class these questions `low` (a verification-method choice), so a default never stops a run at `standard`; at `strict` they must still be
answered or waived. An instrument that is **not onboarded is never asked about and never chosen**: the plan lists it as "available after onboarding".

**Method choice** (`hil.lab.plan_need`), per requirement whose proof includes hardware and whose text states a frequency (with a unit) or a level: a scripted,
onboarded instrument connected for this design; else a manual one (the owner types the reading); else the on-chip method, which is always there and is always kept.
So a requirement keeps its on-chip evidence, and gains an independent check beside it when one is wired. An instrument whose range or accuracy cannot meet the
requirement is left out with the reason (an accuracy figure must be three times better than the tolerance). The choice is `build/lab/plan.json`, the steps are
`lab_steps.yaml` in the design, and `BRINGUP.md` gets a `Lab instruments` section between two marker lines, regenerated at every visit of stage 9 so a rewrite of the
file by the model does not lose it. A design with no lab at all gets nothing written. `flow/bringup.py` runs the steps as a step `lab_instruments` (after the UART tests or
the bus checks; present only when `lab_steps.yaml` exists) and `python -m hil.lab_bringup run <design>` runs them alone.

**Safety** (`hil.lab.check_drive`, called by every adapter before any `configure` that drives, and by the runner before the owner is even asked). Refused: an output the
lab file does not list; one marked `never_by_script`; an instrument not onboarded; a value above the output's `max_v`, `max_a`, `max_dbm` or `max_hz`; a limit that
needs a value the step does not state; RF without 30 dB of attenuation or a declared dummy load; a voltage above the VCCO of the pin it is wired to. Every step that
drives a signal into the board is marked `DRIVES` in `BRINGUP.md`, carries the permission action `drive_instrument_output` (brief 222's permission modes list it and
its `lab_limits` never-rule stands for these checks), needs the owner to type `yes` at run time, and every output is switched off at the end of the run whatever happened.
A manual instrument is set by the owner, never driven. No input of this module reaches a supply: the example profile lists the M2K supplies as `never_by_script`.

**Readings.** A scripted step returns `fda-measurement/1` (one value, its unit, channel, instrument, uncertainty if known) through the instrument contract
(`describe`, `configure`, `arm`, `capture`, `close`; `hil/lab_drivers.py`: adapters for the Red Pitaya and the M2K over the existing `hil/instruments` modules, a manual
adapter and a mock). A manual reading must carry its unit (`25.0001 MHz`): a bare number is refused, a unit of another quantity is refused, and a reading about a
thousand times off the expected value is flagged as a probable unit slip. Each row of `build/lab/results.json` records the method (`scripted`, `manual`, or `dry_run`),
what was typed and the error in ppm. A dry run (mock instruments) is marked `dry_run`, has `evidence: false` and is never counted.

**The requirements report** gains the method on each row: `instrument (counter A on pin C3, scripted): pending | pass | fail`, `dry run against a mock, not evidence`, or
`instrument: none, on-chip only (<why>)`. A failed instrument reading fails the requirement; a passed one does not pass it alone (the design's own evidence is still
needed); a dry run changes nothing.

**What a user could get wrong, and what happens.**

- *A probe on the wrong pin.* Not detectable by the harness. The wiring step asks you to confirm each channel's pin before the first reading, and the plan prints the pin it
  assumed; a wrong pin shows as a reading nowhere near the expected value or "not enough edges".
- *A manual reading in the wrong unit* (kHz for MHz): a bare number is refused, a wrong quantity is refused, a value about 10^3 or 10^6 off is flagged and fails.
- *A lab file with an output that has no limit*: a validation error, and the file is not used. A wrong limit that is too high is yours: the harness enforces the number
  you wrote, and the example profile's `max_v` for the M2K AWG is a starting value the owner confirms per design.
- *An accuracy left out.* The step carries the caveat "the instrument's accuracy is not recorded: a pass is a coarse independent check". Do not read it as an
  instrument-grade measurement. A figure you put in (`accuracy_ppm`) is trusted, not measured.
- *An instrument marked onboarded that was never connected.* The harness cannot tell: `--usb` only shows what is plugged in. The first real run fails at the first reading.
- *A mock instrument (`mock: true`) in a real profile*: it answers dry runs and CI only; a real run of a mock row is marked `mock` and the report does not count it.
- *Two lab files.* The design's file wins for the fields it states. A connection to a channel the instrument lacks is dropped with a problem listed (`python -m hil.lab`).
- *The measurement needs are found by rules on the requirement's words* (a frequency with a unit near "measures", "within", "ppm", "clock"; a level with a voltage). A
  requirement phrased otherwise gets no instrument step; the plan lists none for it.

Tests: `hil/tests/test_221_lab.py` (file schema, merge, method choice, safety limits, adapters on fakes, steps, dry runs, manual prompts), `agent/tests/test_221_lab_interview.py`
(gap questions, risk class, answers recorded, report column), `flow/tests/test_221_bringup_lab.py` (the bring-up step). Example: `results/221_lab_instruments`.

## The Red Pitaya as a target and an instrument (brief 225)

The owner's Red Pitaya STEMlab 125-14 (original generation, v1.1) is a board the agent can target (`--board redpitaya_stemlab_125_14`, [boards/redpitaya_stemlab_125_14](../boards/redpitaya_stemlab_125_14/README.md))
and, in the same box, a lab instrument (brief 221's `redpitaya` entry). Two build modes (shell: the design is a block in the vendor's FPGA project, for instruments; bare: the agent owns the whole PL), volatile loading
by a script the owner runs, and the rule that the box is never both at once.

- **Board file.** Part, clock, fast ADC and DAC, E1 and E2, LEDs, the PS-side address window, power and loading, each with its source (the vendor's BSD-licensed FPGA repository at a pinned commit and its documentation read on 2026-11-26) or marked unconfirmed.
  The Vivado 2026.1 Basic tier covers the part (brief 95's licence probe). A smoke design was built through the bitstream. A request naming another Red Pitaya model (Gen 2, PRO, Z7020, 4-Input, SDRlab) is not taken for this one (`other_models_after` in the catalogue).
- **Shell builds.** `python3 tools/rp_shell.py prepare <dir> [--block FILE.sv --slot7 MODULE --slot6 MODULE]`, `build <dir>` (the vendor's script, one heavy slot, under a memory-capped scope), `package <dir> <out>` (`fpga.bit.bin`, `build.json`).
  The block has the ports of [rp_user_block](../boards/redpitaya_stemlab_125_14/shell/rp_user_block.sv): the shell's bus (a one-cycle access, `ack` in the next cycle, `err` with `ack` on failure), IN1 and IN2 samples, and two DAC terms added after the factory generator and PID. The block keeps that one-cycle convention: `tools/rp_shell.py` puts [rp_bus_adapt](../boards/redpitaya_stemlab_125_14/shell/rp_bus_adapt.sv) in front of every block (brief 243), because the vendor's clock domain crossing bridge holds the request until the ack and reads `rdata` two to three clocks after it, so an unadapted one-cycle block reads 0 on the board (build `170300fd`).
- **Goal kind "block for a shell" (brief 235).** `python -m agent run <spec> --board redpitaya_stemlab_125_14 --block-for-shell` (optionally `--block-for-shell <file>`, a file in `boards/<board>/shell/`; default `shell.yaml`) says the design is a block inside a supplied shell, not a board top. It implies `--no-shell` and writes a `.block_for_shell` marker in the design. The stage-1 constraints gate (`check_constraints`) then checks the block's interface to the shell instead of board pins: `design.xdc` may be empty or absent and may not carry a pin, I/O standard or port reference (`FDA-BLK-1`), a `create_clock` (`FDA-BLK-2`) or any other timing command (`FDA-BLK-3`; the shell's constraints own the clock and every crossing); the top module must have every port of the shell interface, with its direction and width (`FDA-BLK-4`, `FDA-BLK-5`), and no other port (`FDA-BLK-6`, it would float). `board_constraints` answers that a block has no pins. The shell interface of the Red Pitaya shell is [shell.yaml](../boards/redpitaya_stemlab_125_14/shell/shell.yaml) (the ports of `rp_user_block`). What this does not do: it does not check the register map, the block's timing inside the shell (that is the shell build's timing report, `tools/rp_shell.py`), or any other board; a board with no `shell/shell.yaml` is refused at the command line. Brief 225's gate failed stage 1 in 3 of 7 runs for the board-top rules; whether this kind removes those failures is measured in the brief 235 report (a count of runs, not a rate).
- **Loading.** `python3 -m hil.redpitaya_load script <package> --block <name>` writes the owner's script (volatile load with `overlay.sh v0.94 <file>` or `fpgautil`, verification from the loader's files, on-board checks, `RESTORE=1`). `DRY_RUN=1` prints every board command and calls none.
- **Mode in the lab file.** An instrument entry with `is_board: <board>` may carry `mode: {state: factory_instrument}` or `mode: {state: target_loaded, build_id: ...}`; the design's lab file or its `build.yaml` names the `target_board`, and may say `design_is_instrument: true`.
  Such an instrument is never planned, asked about or run for a design that runs on it (or while it is loaded); the plan says why, and every run row has `instrument_mode`.
- **The lab tool and `lab_limits`.** `drive_instrument` (permission action `drive_instrument_output`) is registered; the `lab_limits` never-rule calls `hil.lab.check_drive` over the lab merged for the design, so an over-limit request, an unknown or not-onboarded instrument,
  an output a script may never enable, or a value the request omits is refused in every mode, `full` included. The tool records an approved request in `build/lab/drive_requests.json` and enables nothing; the owner-run bring-up script does.
- **The `redpitaya_os` never-rule.** Writing the board's SD card, boot files or OS image, running its updater (`ecosystem-update`, `apt upgrade`), or turning its factory SCPI server on, is refused in every mode (in tool arguments, in a script, and for a file the agent writes).
  `overlay.sh` and `fpgautil` are not matched.
- **Self-test loop.** OUT1 into IN1 with a short lead (IN1 is on LV: +-1 V) lets a design generate and measure without another instrument. The owner fits the lead with the board unpowered; the pulse generator's self-test uses 0.25 V and refuses above 0.5 V.

What a user could get wrong: loading a design and then expecting the factory oscilloscope (it is gone until a power cycle or `RESTORE=1`); a signal above +-1 V into IN1 (LV); a design driving OUT1 into something unprotected;
reading an unmapped slot from Linux (the stub answers with a bus error and the PS's reaction is not documented); trusting the 125 MHz oscillator for a ppm claim (the vendor states no accuracy).
Measured examples and their status: [results/225_redpitaya](../results/225_redpitaya/README.md).

## Generated documents: requirements, verification plan, design specification (brief 267, `agent/graph/gendocs.py`)

Three documents, one per role lane, written into `docs/` of the design folder. Code fills every number, ID, hash and status from the records; the model writes only the prose blocks; a gate refuses a document whose filled blocks disagree with the records (the pattern of the end-of-run handover, `agent/graph/document.py`).

| Document | Owner | Written | Filled from |
|---|---|---|---|
| `docs/REQUIREMENTS.md` | Requirements agent, with the user | after stage 0 (the freeze) | `spec.yaml` (else `verif/testplan.yaml`), `verified.json`, the rationale data, `build/requirements/spec_returns.json` |
| `docs/VERIFICATION_PLAN.md` | Verifier | after stage 2 (before its tests are trusted) | `verif/testplan.yaml`, `verif/mutants.yaml`, checkers and formal jobs, `verified.json`, `flow/verif_floors.yaml` |
| `docs/DESIGN_SPEC.md` | Designer | after stage 2, refreshed at the end of the run | `architecture.yaml`, `spec.yaml`, `handover.yaml` |

- **Format.** A header (`Owner`, `Status`, `Version`), then sections whose body sits between `<!-- filled:NAME -->` and `<!-- prose:NAME -->` markers. The requirements table has ID, SHALL/SHOULD/WILL, the requirement, the verification method (T test, A analysis, I inspection, D demonstration), the named evidence, its status and its origin (confirmed by the user, a derived default, or where it is written); a rationale table, the defaults and confirmations, the interface contract and the change record after spec returns follow. The version is a hash of every block.
- **Gate.** `python -m flow.gendocs <design> --check` (CI runs it on the committed designs): each filled block must equal what the records give now, prose may carry no number the records do not give, the version must be the hash of the blocks, and the status line must agree with `docs/approvals.json`. A model reply is merged by `merge_prose`: only the named prose blocks are taken, a key that names a filled field is ignored, and a paragraph with a number the records do not vouch for is refused.
- **Sign-off.** The status line reads `generated, not approved` or `approved by <user> on <date> (version <hash>)`. Approval is the Navigator's Approve button on the Live page (`navigator/docsview.py`): it needs the person's name and the version the page showed, and only a document that passes its gate can be approved. Approving the requirements document is the freeze (`build/requirements/user_freeze.json`); approving the verification plan is advisory: a run continues unapproved and its `summary.json` (`documents`) says so. No role can write `docs/approvals.json` or a document (the role jail refuses it by name), and no generator or gate writes an approval.
- **Walls.** `DESIGN_SPEC.md` is designer-side: the Modeller and the Verifier are refused it by name. `VERIFICATION_PLAN.md` is readable by the Verifier and the Designer; `REQUIREMENTS.md` by every role. The who-sees-what matrix on the site has the three documents as columns, found by the same jail probes.
- **Given documents** (brief 261's artefacts). `--given-spec REQUIREMENTS.md`, `--given-tests <folder with VERIFICATION_PLAN.md>` and `--given-rtl <folder with DESIGN_SPEC.md>` accept a document in these formats (written by hand in the same table shape is fine). `gendocs.parse` refuses a malformed one with the line and the reason. A given document is kept, locked, in `docs/given/`; a design specification is context, never taken as requirements.
- **Prose.** One model call per new document (`--docs on`; prompt text in the private knowledge repository, `graph/gendocs/`); a refresh keeps the prose already there. With `--docs off` the filled blocks are still written when `gendocs` is run by hand, and the prose blocks read "Not written".

Measured: [results/267_documents](../results/267_documents/README.md).

## Roles at the same time: the checkpoint bus (brief 265, `--concurrency on`, off by default)

Today (`--concurrency off`) stage 2's roles run in turn: the Modeller, the Verifier, then the Designer. With `--concurrency on` they run as two lanes: the **verification lane** (Modeller, then Verifier) and the **design lane** (Designer) start together from the frozen specification and are joined before the stage-2 gate. A repair visit that only the Designer owns runs as one lane. The default is unchanged, and so is every prompt: the only request difference is the `bus` tool (schema 1.26.0), offered to the three stage-2 roles in this mode only.

- **Checkpoint bus** (`agent/graph/bus.py`). Each role posts typed, stamped checkpoints to an append-only log, `build/checkpoints/<role>.jsonl` (one `O_APPEND` write per line, so the Claude Code tool server, a separate process, and the run share it). Kinds: `spec_frozen`, `port_list_frozen`, `requirement_changed`, `model_ready`, `test_plan_ready`, `tests_compile_stub`, `tests_ready`, `results`, `coverage_holes`, `rtl_snapshot` (written, lint_clean, sim_ready), `synthesis_done`, `implementation_done`, `bitstream`, `verification_started`, `implementation_started`, `superseded` and `note`. A checkpoint carries identifiers, hashes, counts, port names and pass/fail per requirement id, never a working file; the one text field of a result, the replay (the failing check's name and message), is delivered only to roles that may read the RTL. A note is delivered only when the addressee calls `bus read`: no prompt tells a role to, so in the live runs notes the Designer posted were never read by the Verifier.
- **Walls.** Which role may read which kind is generated from the same read lists as the file jail (`roles.ROLES`), never typed: a field derived from an artefact's text is delivered only to a role whose jail may read that artefact (`bus.matrix()`, `bus.visibility()`). A post is refused, and logged in `refused.jsonl`, when it breaks its schema, when the poster may not post that kind, or when its payload quotes 20 consecutive characters of a line of a file one of its readers may not read (the leak guard). The Designer's jail reads every file of the design (the existing one-way wall: it can read the model and the tests and cannot write them); the bus keeps to ids for it.
- **Communicable.** The `bus` tool: `read` (what the role may see), `post_note` (at most 300 characters, to another role or the user; delivered only to the addressee, through the same walls) and `wait` (for a kind of checkpoint, at most 120 s; it says plainly when none came).
- **Snapshots.** A snapshot is the SHA-256 (12 hex digits) of the design's own RTL files. A new snapshot supersedes the last: the bus records which work was in flight on the old one, and a result for a superseded snapshot, or for RTL that changed on disk without a new snapshot, is never credited (`Bus.verification`).
- **Verification beside synthesis.** In the stage-2 gate, once lint and the simulation pass, the synthesis of that snapshot starts at once and runs beside the rest of the verification gate (the standards, constants, coverage and spec-test steps); its result is used only if that gate then passes, otherwise it is discarded and the run records why. In stages 3 to 9 an RTL snapshot nobody has verified (a closure step changed it) is simulated in a thread while the stage builds it; a failure fails the stage and routes to stage 2. Stage 9 accepts the bitstream only with a passing verification of the same snapshot (`Bus.accept_bitstream`).
- **Resources.** Heavy-slot rules are unchanged (the synthesis takes a slot as before; simulation-only work needs none). Two model sessions run at once, so the instantaneous spend doubles; `--max-usd` and the stage and run turn caps are shared and checked at the start of each call, so an overshoot is at most one call per lane. `Meter` updates are locked and the per-role turn reserve is per thread; per-role turn and token figures in `role_usage.jsonl` carry `lane_shared: true` while both lanes ran (the Claude Code call records in `claude_code_calls.jsonl` stay per role).
- **What a user could get wrong.** Not combined with `--routing on` or `--kway` (refused at the command line: their per-call state is not shared between lanes). The tests run once, at the gate, against the snapshot the Designer lane left: the lanes overlap the *writing*, not the running of the bench. A lane that fails is held until the other lane's current call ends (a running call cannot be cancelled), then its error is raised, a run-level stop first. In the first visit the Designer writes without the Verifier's tests on disk, which it can read in turn mode; this changes what it writes. `tests_compile_stub` is defined and read-restricted but nothing posts it in this version. The Navigator's Live page shows both lanes with their checkpoints and the notes (`/api/live/lanes`).

Measured: [results/265_concurrent_roles](../results/265_concurrent_roles/README.md).

## Portable RTL for systems that are not FPGAs (brief 268, `--target portable`, `rtl.target`; `fpga` is the default)

`rtl.target: fpga | portable` is a setting. `fpga` is today's behaviour, byte for byte (the request goldens are unchanged): the Designer writes for an FPGA and follows AMD's guidance. `portable` asks for
synthesisable RTL an integrator can take into another system: an ASIC or standard-cell flow, or another vendor's FPGA. It implies, each shown in the interview and overridable with a reason recorded in
`rtl.overrides`:

- no vendor primitive, XPM macro, synthesis attribute (`(* ... *)`, pragma comment) or vendor package in synthesisable RTL;
- `rtl.initial_values: deny` (an explicit value needs a recorded reason, finding `PORT-OVERRIDE`), no `initial` block outside `ifndef SYNTHESIS`, and a reset on every state register;
- the reset style `rtl.reset_style: sync` (the FPGA house rule and the default) or `async_assert_sync_release` (asynchronous assert, synchronous release through one reset-synchroniser module; ASIC libraries often prefer it), asked in the interview;
- each memory alone in a module named `<name>_mem` and each clock-domain crossing in a module named `<name>_sync`, so an integrator swaps a compiled SRAM macro or a library cell for one file; no clock gate (a clock enable instead); no tri-state or `inout` inside the block.

**Where the setting comes from** (`flow/portable_setting.py`, first one set wins): `--set rtl.target=...`, `rtl_settings.yaml` (written by the harness from `--target` or the interview's answer; a role cannot write it), `spec.yaml` `rtl:`,
`architecture.yaml` `rtl:`, `flow/gates.yaml`, then `fpga`. **How to set it:** `python -m agent run spec.md --target portable`; the Navigator has a Target choice ("FPGA" / "Portable RTL for any system") with a one-line note, on Your request and, for a course task, on the Start page; the
interview asks `rtl.target` once when the request mentions an ASIC, a standard-cell flow, another vendor or IP for another system (default `portable`, the reason names what it is and is not), and asks the reset style whenever the target is
portable. The answers are recorded in `spec.yaml` (`rtl:` with who gave each) and `rtl_settings.yaml`, and the grill-me phase shows them with the other settings.

**What is checked, all by code and with open tools** (rule family HDL-PORT-01 to HDL-PORT-06 in [hdl_coding_standard.md](hdl_coding_standard.md), `flow/checks/portable.py`):

| Check | What it does | Finding codes |
|---|---|---|
| `portable` | A text scan (comments, strings and `ifndef SYNTHESIS` regions blanked; SystemVerilog and VHDL), then a Yosys elaboration (slang for SystemVerilog, the ghdl plugin for VHDL) read through the netlist | `PORT-PRIM`, `PORT-ATTR`, `PORT-INIT`, `PORT-SIMONLY`, `PORT-TRISTATE`, `PORT-OVERRIDE` (text); `PORT-RST` (a register on a feedback cycle with no reset), `PORT-RSTSTYLE`, `PORT-MEM` (a memory outside `*_mem`), `PORT-SYNC` (a register-to-register path between two clocks outside `*_sync`), `PORT-CLKGATE` (a clock made in logic) |
| `portable_synth` | `synth -top <top>` with no FPGA technology mapping, then `check -assert`; cell counts and a gate-equivalent estimate | `PORT-SYNTH-UNKNOWN` (a module the open tools do not know: a vendor primitive), `PORT-SYNTH-LATCH`, `PORT-SYNTH-UNMAPPED`, `PORT-SYNTH-CHECK` (multiple driver, combinational loop, undriven used signal), `PORT-SYNTH-INITSTATE`, `PORT-SYNTH-NOTRUN` |

Both are gates when the target is portable and advisory otherwise: an `all` run on an FPGA design leaves them out (the digest names the reason); run by name they give the advisory view. Under `portable`, stage 2's exit requires no blocking finding
(`ev["portable"]`, `agent/graph/stages.py` `portable_stage`; the stage machine's gate list is unchanged, so a default run has no such gate), and the Designer's conventions gain the guidance text (a private prompt, `graph/run/portable_note`, and the KB skill
`portable-rtl-coding`). The run summary says which evidence applies to a user whose system is not an FPGA: the portable check, Yosys generic synthesis (illustrative gate equivalents, not a library figure) and the simulation results; Vivado numbers are an FPGA cross-check only
and can be skipped with `--stop-after`.

**Library scan** (`python -m flow.portable_scan --write`): the same checks over every `ip_lib/*` block (a generated `ip_lib/<name>/portable.json` with `portable: {status: yes | no | variant, reasons: [...]}`; never edited by hand) and every `designs/*` folder (the summary
file only). `variant` means the block's `ip.yaml` declares implementation variants and every finding sits in a file the top does not hold, so a portable variant exists.

**What it does not do.** Not ASIC sign-off: no scan or DFT insertion, no power intent (UPF), no library-cell clock domain crossing sign-off, no physical design, no foundry PDK. The claim is portable, synthesisable RTL that open tools accept, verified in simulation, and nothing more. The structural rules are
heuristics with stated limits: a state register is one on a feedback cycle through its own data inputs (a pipeline register is data), a reset's style is judged from the net's name when it comes from outside the module, an asynchronous *input* taken by an unwrapped register is not seen (only a path between two internal clocks is), an
open-PDK area and timing estimate (Yosys `abc -liberty`, OpenSTA) was not run because no liberty file is on the build machine, and a mixed SystemVerilog and VHDL design is judged one language at a time. Measured: [results/268_portable](../results/268_portable/README.md).

## Requirement-writing rules and EARS patterns (brief 269, `flow/req_style.py`, advisory)

Stage 0's requirements work is checked against ten writing rules that the public UNSW "Requirements Writing" course teaches (it follows the INCOSE Guide to Writing Requirements, which is members-only and not claimed here) and records each requirement's EARS pattern
(Mavin et al., RE'09). Code finds what code can: vague and superfluous words, escape clauses, "and/or", a compound statement, a number with no unit, a measured quantity with no range or tolerance, pronouns, a negative requirement, a cross-reference in place of the
content and a missing verification method (rule family `REQ-STYLE-01` to `REQ-STYLE-10`, [requirements_style.md](requirements_style.md), `flow/req_style_rules.yaml`, KB skill `procedures/requirements-review/requirement-writing-rules`). Words that are vague only in some
sentences go to the reviewer's model in one call (`style_judge`, private prompts `graph/readiness/style_judge_system` and `_user`); the reply is checked in code.

In round 1 each finding is an **advisory question** (not blocking, at most three for a requirement and eight in a run) to whoever answers the interview, and a requirement whose condition follows its response gets one **EARS rewrite offer**: a yes applies exactly the
offered text and records who accepted it, a no keeps the requirement as written, and a requirement is never changed without an answer. The generated `docs/REQUIREMENTS.md` shows the pattern, the acceptance criterion and the verification method side by side.
Not claimed: conformance with the INCOSE guide, a measure of whether a requirement is right (only how it is written), or a rewrite of any existing frozen specification. Measured: [results/269_requirements_style](../results/269_requirements_style/README.md). Rules 1.1 (brief 277: negatives that say "no", "nothing" and "not", a closed list of size words, no pronoun from an all-caps name, "rather than" and the preposition "about" not vague, list values not quantities) are measured on a fresh blind sample in [results/277_req_style_recall](../results/277_req_style_recall/README.md): negatives recall 1.00, vague-word recall 0.20 (target 0.70 not met). Rules 1.2 (brief 281: the words both readers marked, "so slow" and "light load" patterns, no "could" inside a description, no pronoun from "this requirement" or "make it possible", no unit finding on a brief, decision or version number) are scored on a second fresh sample in [results/281_req_style_rework](../results/281_req_style_rework/README.md): vague recall 1.00 but precision 0.57 (target 0.70 not met), pronoun precision 0.71 (target 0.85 not met). Rules 1.3 (brief 288: no vague-word flag inside a fixed term such as "fast path" or "a good FCS", none for "would" in a relative clause, no unit flag on a parameter value such as "W_OUT 2") removed wrong flags with no true positive lost on all four label sets, including held-out labels scored once: [results/288_req_style_false_flags](../results/288_req_style_false_flags/README.md).

## Resuming a hardware pause (brief 348)

At stage 9 the run pauses before the first board action (`pending.json`: `kind: review`, `hardware: true`, the bitstream hashes the approval will be bound to). Answer it with
`python -m agent resume <run-id> --reply '{"decision": "approve", "by": "<who>", "note": "<why>"}'`. The review node reads the reply, writes `hw_approval.json` (bound to the hashes,
used once) and the bring-up tool is then offered the board.

* **What the review reads as the owner's hand edit.** Any change to the design directory between the stage's snapshot and the reply, except the files the harness itself wrote in the
  meantime. The paused-run record (brief 219) runs the DOC step at the pause, which writes `README.md`, `AGENT.md`, `handover.yaml` and `docs/`; their hashes are kept in
  `<run>/paused_record_files.json`, and a file still at that hash is not a hand edit. Before brief 348 they were read as hand edits (333-rate, 21 December): the approval became
  "asked for changes", the stage ran again and paused again, and no board action was offered. Your own edit of any file, including one the record wrote, still turns an approval into
  "asked for changes" (the edited files must pass the gates first).
* **A reply that did not take.** `resume --reply` with no question waiting runs nothing, prints why on stderr and exits 6. An approval of a hardware pause that comes back as the same
  hardware pause (the review recorded something other than approve) prints what it recorded, says no board action was offered, and exits 6. The JSON on stdout has
  `"status": "reply_not_applied"`. Exit 6 means "your reply changed nothing: read the message".

* **What the paused record says about stage 9 (brief 355).** At the pause `summary.json`'s `gates_last` counts the visit that built the bitstream: `true` for stage 9 when the approval is the only thing it waits
  for. The approval stays visible as pending: `paused.approval` is `"pending"`, `stop` says the run is paused, `clean_stop` is false, and there is no `approvals` entry for it. The handover keeps the stage as
  `not-run` with a gap saying that nothing has run on a board, so a paused design is never "signed-off". The saved run state is not changed, and the reply adds the visit's one history entry as before.
  Before this, `gates_last` at a pause still held the visit before: `false` when an earlier stage-9 visit had failed and been repaired, and no entry when there had been none. The December success-rate runs were
  scored with that behaviour and are not rescored. A reader that took a missing stage-9 entry to mean "paused" should read `paused` instead.

## What the flow says about its own checks (brief 416)

- **Turns.** A stage holds turns back only for a role that still has to run in this visit. A role that runs after it (the judge's test turn, the coverage
  round, a repair visit without the Designer) gets what is left of the stage's budget.
- **A role cut short.** A role given no turn, or that ran out of turns or time, is not recorded as having chosen to write nothing.
- **Cut logs.** The verification gate's `BAD` lines count as failing lines. When failing lines are lost in a cut, the marker says how many.
- **Re-planned checks.** A proof replaced by another method reads "formal: not run, checked by simulation instead (reason)", never "pass". Gate verdicts
  are decided by the replacement's result, as before.
- **Coverage.** Where no Verilator coverage run was made, the handover says that no coverage was collected and gives no percentage for it
  (handovers of runs from 26 December 2026; an earlier one is re-derived in the words it was written in). The functional bins are
  counted by the bench itself: where they were collected they are given, and only line, toggle and cover properties are said to be missing. A cover property
  that nobody measured is not diagnosed and is no hole for the coverage round (brief 420).

## Review and rewind (`agent/graph/review.py`, `snapshot.py`)

Each stage end writes a self-contained page (light and dark, no external assets): gates, inputs and outputs, the
spec summary, the block diagram from `ARCHITECTURE.md`, testplan and coverage, a waveform, timing / utilisation /
power from `gates.json`, the budget and the decision. The snapshot is a commit in the run's own git directory plus
the stage's `.dcp` files and a SHA-256 manifest. Rewind to stage N restores the files and checkpoints of the end of
stage N, checks every hash, and continues at stage N with the reviewer's note (`resume --rewind N` also restores the
LangGraph checkpoint saved there). Before stage 9 programs the board the graph always pauses for approval, because
`hw_checks.py` runs on the host (see the isolation note in [agent_core.md](agent_core.md)).

## Review replies, the architecture gate and the owner ledger (brief 05d)

A review reply is `{"decision": "approve" | "edit" | "rewind" | "supply", "by": ..., "note": ..., "role": ..., "to": N,
"files": {...}}`.

- **approve** at stage 1 writes the architecture approval (`build/approvals/architecture.json`: who, whether the agent
  or the owner wrote it, the SHA-256 of `ARCHITECTURE.md` and `architecture.yaml`). `--review off` writes it at once as
  `auto`. Stage 2 will not start RTL without a matching record; a later change reopens stage 1.
- **edit** takes `note`, the owner's prompt, given to `role` (`clarify`, `model`, `tests`, `rtl`; default the stage's
  writer). With no note, the owner's hand edit is gated again and the agent does not touch the files.
- **supply** (stage 1): `files` holds the owner's own `architecture.yaml` and/or `ARCHITECTURE.md`; they are validated
  when written and recorded as an owner contribution.
- **Hand edits.** The agent does nothing while a review is paused, so any file that differs from the stage snapshot at
  the reply (outside `build/` and `BUILD_NOTE.md`) is an owner edit: committed separately in the run's snapshot
  repository with author `owner`, then gated again. `agent/graph/ownership.py` keeps the ledger
  `build/who_did_what.json` and the "Who did what" table in `BUILD_NOTE.md` (owner, agent, auto), which the gallery reads.

The page also shows, for line-by-line review, the RTL diff against the previous stage, the requirements with their
tests and bins, buses as hex waveforms, `design.xdc` in full with each pin traced through the master XDC to the board
inventory, the proof-method traceability table and the design-standards results.

## Permission modes (brief 222)

What a run may do without asking is set by a **mode**, with optional per-action **overrides**, and a short list of things that are **never** allowed. The code is
`agent/core/permissions.py` (no model involved); the Navigator's **Permissions** page sets it ([navigator/README.md](../navigator/README.md#permission-modes-brief-222)).

```
python -m agent run spec.md --permissions ask                     # plan | ask | auto | full
python -m agent run spec.md --permissions auto --deny run_vivado --allow read_board --ask-above-usd 2
python -m agent resume <run-id> --permissions auto                # change the mode of a run (what the old mode had granted is dropped)
python -m agent resume <run-id> --reply '{"decision": "allow"}'   # answer a permission question
```

### The modes

| Mode | In plain words |
|---|---|
| **Plan** | Reads and plans only. The interview and the architecture run, and an estimate of time and cost is written (`plan_estimate.json`: the stage limits and run caps, labelled as limits, not a prediction). No file is changed after the architecture stage, no simulation or build runs, the board is not touched. The run stops with the architecture written and **not approved**. |
| **Ask** (the Navigator's default) | Runs simulation and checks itself; asks before every other gated action. |
| **Auto within limits** (the command line's default) | Edits, Vivado and model spend run without asking, inside the run's budgets. Still asks before programming a board, writing registers, driving an instrument and raising a budget. This is what a run did before brief 222, so a command with no flag behaves as it always did. |
| **Full auto** | Also programs SRAM, writes registers and drives instruments (inside the lab file's safety limits), and stops at the budget caps: it never raises one. |

### The gated actions, and what each mode does with them

`allow` = runs without a question; `ask` = the run pauses and asks; `deny` = the run stops at that point with the reason.

| Action | What it covers | Plan | Ask | Auto | Full |
|---|---|---|---|---|---|
| `edit_design_files` | writing RTL, tests, constraints, scripts (stage 2 on; the spec and architecture the first two stages write are the plan) | deny | ask | allow | allow |
| `run_simulation` | simulation, formal, mutation, lint, open-source synthesis and equivalence checks | deny | allow | allow | allow |
| `run_vivado` | Vivado synthesis, implementation, bitstream (from stage 2: once lint and simulation pass, the RTL stage's gate runs a synthesis) | deny | ask | allow | allow |
| `spend_model_money` | going on once the run has spent more than `--ask-above-usd` (default $1.00) | deny | ask | allow | allow |
| `raise_budget` | `resume` with a higher `--max-usd` or `--budget-scale` than the run started with | deny | ask | ask | deny |
| `approve_architecture` | accepting the architecture as the plan the RTL is written from | deny | ask | allow | allow |
| `approve_stage` | a person's approve/edit/rewind at the end of every stage (as `--review on`) | allow | ask | allow | allow |
| `program_board_sram` | loading the bitstream into the board's SRAM (never flash) | deny | ask | ask | allow |
| `write_board_register` | the bring-up, which writes the design's registers on the board | deny | ask | ask | allow |
| `drive_instrument_output` | enabling a lab instrument output (brief 221) | deny | ask | ask | allow |
| `read_board` | the Navigator's read-only board actions | deny | ask | allow | allow |
| `use_knowledge_bank` | the private knowledge bank and the IP library (today a local clone behind the access key; the switch for any remote fetch) | allow | ask | allow | allow |

Overrides (`--allow`, `--ask`, `--deny`, or the Navigator's per-action column) replace one cell. A `deny` from the mode or an override is never lifted by a question: nobody is asked about it.

### Never, in any mode

Code checks, run before the mode is read (`never_violation`, `check_script`, `lab_limits_violation`, `check_hard_cap`), so no flag, file or answer reaches them. The Navigator lists them as fixed.

- writing flash or configuration memory (QSPI, `.pof`, `.mcs`), an SD card or eMMC (`program` takes only `target: sram`);
- writing a boot image (`BOOT.BIN`, `.bif`, `.jic`);
- programming eFUSE or BBRAM, or loading a key into a device;
- enabling a laser anywhere except the design's own bring-up step;
- driving an instrument output beyond the lab file's limits, or one the lab file lists as never enabled by a script (a limit the file does not state is zero, never assumed free; brief 225: `never_violation` calls `hil.lab.check_drive` for the lab tool `drive_instrument` over the lab merged for the design);
- changing the Red Pitaya's SD card, boot files or OS image, running its updater, or turning its factory SCPI server on (brief 225; a volatile `overlay.sh` or `fpgautil` load is not matched);
- a cost cap above the hard cap (`HARD_CAP_USD`, $35: the FPGA share of the key).

The scan covers the arguments of the tools that touch a board or an instrument and the path of any file the agent writes. It does not read file contents (an AES core's RTL may say `key`) or the
arguments of the simulation tools, and it is not a sandbox: it stops the agent's own tool calls, not a person's shell.

### Where it is decided

- **The start of every stage** (`permission_entry`): the stage's actions are looked up (the graph's own gates count: stage 2 simulates and, once that passes, synthesises; stage 3 on runs Vivado). A `deny` stops the run (`stop` starts
  `permission denied:`, with `stop_detail.permission` naming what is needed and how to change it); an `ask` pauses on a `permission` interrupt; an `allow` goes to the log.
- **The end of a stage**: `approve_stage` and (stage 1) `approve_architecture` set `ask` pauses for a person (the existing review interrupt); in Plan, `approve_architecture` is `deny`, so the run stops after stage 1 with
  the architecture left unapproved (no `architecture_approval` is written).
- **The stage-9 hardware approval** asks for `program_board_sram` and `write_board_register` together, with the bitstream in front of the person (so the board is not asked about at the start of stage 9). In Full, or with both
  allowed by an override, there is no pause: the run records "allowed by mode full" and goes on.
  **Brief 329: the approval is bound to the bitstream and used once.** The review page and the interrupt show the SHA-256 of every bitstream (`build/base/*.bit`, `build/ila/*.bit`). Approving writes `<run>/hw_approval.json`
  (the hashes, the design, the run id, who, when, `used: false`) and grants the two board actions as single-use grants. The first tool call that programs or writes (`program`, `bringup`, `axi_board_run`, `debug_capture`) re-hashes
  the bitstreams in `build/`: a different hash refuses the call with `hw-approval-hash` (the approval is not used up by a refusal) and the stage asks again; a call that passes marks the record `used` and drops both grants, so a
  second programming, or a second stage-9 visit, asks again (`hw-approval-used`). A stage-9 visit whose record is used, missing or for another bitstream sets `rt.hw_revoked` and pauses for a new approval. **Brief 330: the check covers every grant of a board-programming action, not only the single-use ones**: a reusable grant (for example one written into the run's `permissions.json`) gives no way round it, and with no approval record, a used one or another bitstream the call is refused (`hw-approval-used`, `hw-approval-hash`). A mode that allows
  the actions by rule (Full, or an override) has no record and is not bound: the grant the run writes for it is marked `by_rule` and the gate skips only that kind (a reusable grant that already exists beside it stays bound). The `by` of a reply is what the person typed: every record and page that shows it says "stated, not authenticated" (`hw_approval.json` `by_status`, the review page and index, `permissions.json` grants,
  BUILD_NOTE.md, the history row's `approval.by_status`). Read-only board actions (`read_board`) are not bound.
- **Every tool call** (`registry.dispatch` calls `tool_gate`; the Claude Code arm's tool server calls it too, through the run directory): the never-rules, then the run's `permissions.json`. A call that needs an action
  the run has not been granted is refused with the reason (`permission-not-granted` or `permission-denied`), never a crash; the model is told not to retry.
- **A tool added later** (brief 221's instrument tools) is gated by `register_tool_action(tool, "drive_instrument_output")`, and is also scanned by the never-rules.

### Asking, in practice

In the Navigator the question appears on the Live page, in the question panel, with the actions in plain words and *Allow and resume* or *Deny*. **Headless** (`python -m agent run|resume` with no reply),
the run stops at the first ungranted action: it prints `{"status": "needs_permission", "needs": [...], "how": ..., "or": ...}`, writes `pending.json`, and **exits 3**; a run stopped by a refused or denied
permission **exits 4**. Nothing is skipped silently and nothing crashes. Reply with `--reply '{"decision": "allow"}'` (all it asked), `{"allow": ["run_vivado"]}` (only those; the rest are declined), or `{"decision": "deny"}`; or
resume with `--allow <action>` or another `--permissions`. A raised budget on a resume asks the same way (`--allow raise_budget`).

### The record

- `runs/<id>/config.json` has `permissions` (mode, overrides, source, threshold); `permissions.json` is the run's live state (what it was granted or refused, and mode changes on resume);
  `permissions.jsonl` has **every decision**: when, the action, allowed / asked / denied / granted / refused / approved, who or which rule decided (`mode ask`, `override deny run_vivado (command line)`,
  `granted by planner at <time>`), and the stage.
- `summary.json` carries `permissions` (the same, deduplicated) and, in Plan, `plan_estimate`. The handover lists the mode, its source, the overrides and one line per distinct decision in
  `agent_run.permissions` (the times stay in `permissions.jsonl`), and the DOC step's re-check compares it with the run's record.
- A resume keeps the run's own policy, grants included. A different `--permissions` on a resume replaces it and drops the grants.

### What a user could get wrong

- **Full auto on a shared bench.** Nothing asks first: it programs the board and runs the bring-up (register writes) when the bitstream is ready. Use it only when you are watching that board and nobody else is using the
  bench. The board rules of the house (SRAM only, power limit, one board job at a time) are checks of their own and still apply; Full does not suspend them.
- **A deny that blocks a gate the run needs.** `--deny run_vivado` on a run that must build stops the run at stage 2, on purpose. The same for `--deny edit_design_files` at stage 2, or `--deny write_board_register` at stage 9. Remove the
  override and `resume`.
- **Plan is not "no model".** The interview and architecture still call the model and spend (below the threshold; at it, Plan stops). Plan's estimate is the stage limits, not a forecast.
- **The default differs between the two front ends.** The Navigator starts at Ask; the command line with no flag is Auto, so existing scripts and evaluations are unchanged. Set `mode:` in `permissions.yaml` to change the command line's default.
- **A saved setting is not a running run's.** The run keeps the mode it began with.
- **`ask` answered "allow" lasts for the run**, not for one call. Granting `run_vivado` allows every build after it.
- **The never-list is a filter on the agent's tool calls**, not a guarantee about the machine: it does not stop a person, another program, or a script the owner runs.
- **Settings file location.** `permissions.yaml` is in `~/.config/fpga_design_agent/` (`FDA_PERMISSIONS_FILE` for the command line). The command line wins over a project's entry, which wins over the file's default.

### Measured

One real `--harness claude_code` run per mode on a small design (a 4-bit Gray counter; records and the table in [results/222_permission_modes](../results/222_permission_modes/README.md)):
**Plan** ran stages 0 and 1, asked nothing, wrote its estimate and stopped with the architecture unapproved; **Ask** paused for the knowledge bank (stage 0), the architecture review (stage 1) and edit plus Vivado (stage 2), then only
for the per-stage reviews; **Auto** and **Full** asked nothing. None of the four reached the stage-9 hardware pause (Ask and Auto stopped on a failing ILA debug build, Full on a constraints gate at stage 3, by its own `--stop-after 8` choice
it was kept away from the board), so what Ask, Auto and Full do at the board is shown by `agent/tests/test_222_permission_modes.py` with a scripted model and a fake programmer, not by a run. The first Ask runs also found that the stage-2 gate
synthesises: before the fix the tool gate refused that build and the run looped at stage 2.

- **Claude Code runs on the subscription report no cost**, so `spend_model_money` never triggers for them; the stage caps on turns and time still apply.

## Benchmark tasks as agent runs (brief 07a2-prep)

`python -m agent run <task>/spec.md --interview oracle --hidden-spec <task>/hidden/spec.yaml ...` runs a benchmark task.
Four gaps found by the course-tier port are closed; each has a test in `flow/tests/test_07a2_prep.py` or
`agent/tests/test_07a2_prep.py`.

- **Task data.** A `data/` directory next to `spec.md` (or `--data-dir`) is copied to `<design>/data`, read-only for the agent
  (`data` is in the path jail's write-deny list; the Clarifier, Modeller, Verifier and Designer roles may read it), and listed at the end of
  the design's `spec.md`. The simulators find it: `flow.cocotb_run.run` links the files into the simulator's working directory
  (`test_dir`) for the length of a run as `data/<name>` and `<name>`, so `$readmemh("x.hex")` and `$readmemh("data/x.hex")` both
  open it; `flow/prepare.py` copies them into the Vivado build directory (and into the build stamp); the course scoring tool
  links them into `hidden/` for the length of a scoring run.
- **UART-subject designs (`no_shell`).** `--no-shell`, or a `bench.yaml` with `no_shell: true` next to `--hidden-spec`, writes
  the marker `.no_shell` into the design. With it, `flow.cocotb_run.run`, `lint`, the standards check, `flow/mutate.py` and
  `flow/prepare.py` leave out `shell/rtl`, and no `BUILD_STAMP` generic is passed; the prompts' flow conventions say so.
- **Compile order.** `flow/srcorder.py` `order_sv` puts packages and interfaces before the files that import or use them
  (stable; a cycle keeps the input order) for simulation, lint, the standards check, Vivado and the course scoring tool.
- **Register maps.** The interview oracle's text now ends with `registers.map` rendered one register per line, and a quote
  that differs from the file only in white space is accepted (an invented quote is still refused).
- **No OpenRouter.** `--oracle claude_code` (needs `--harness claude_code`) runs the oracle as a tool-less headless
  `claude -p` call (`agent/claude_code_arm/oracle.py`, Haiku by default); any OpenRouter call raises.


Run limits (brief 234, `reports/234_run_limits_report.md`):

- A visit-limit stop names the most recent failed gate that is still open, with its stage and where the failure was routed ("the failure was in stage 4 synthesis (visit 1), routed to stage 1 ...; stage 3 was refused before any gate ran"). Each failed entry of `history` carries `fails`, `cause` and `routed_to`.
- **A reserved stage-2 visit (brief 329).** Stage 2 has 6 visits in all (`STAGE_VISITS`). Its own loop (a failure of stage 2 sends the run to stage 2 again) may use 5; the sixth is held for a cause that a later stage sends back to stage 2 (`stages.STAGE_RESERVED_VISITS`, `stages.entry_limit`, `run.entered_by_route`). 326's p6 r4 spent all six in its own loop, then the constraints stage sent back a real RTL cause and the router refused it (`route_refused_no_visits`). The router still refuses a route when all 6 are used, so the reserve is spent once. A run with an explicit lower `visits_per_stage` has no reserve inside it. **Turn cap of the constraints stage: 40** (was 30; 326's p5 r4 used 30 of 30 and passed, p6 r4 used 31 of 30), in `stages.MACHINE`; seconds and USD are unchanged.
- Visit counts after a route back: when stage N fails and is routed back to stage T (T < N), the stages strictly between T and N start again from zero (they are re-checks of changed work, not repair attempts). Stage N (the one that failed) and stage T (the one asked to change) keep their counts, so a loop that does not converge still ends: on stage N's limit, or on stage T's. Recorded in `routing_events.jsonl` as `route_back_fresh_visits`.
- The run turn cap (default 300) rises from stage 2 on to `max(300, 60 x architecture blocks)`, at most 900, when it was left at the default; an explicit cap stays as given. Recorded as `run_turn_cap_scaled`. The USD cap is unchanged and is what bounds the spend. Brief 334 keeps 30 turns on top of that cap for stage 9 (`stages.FINAL_STAGE_TURN_RESERVE`; the bring-up guide and the last gates; the passing runs used 11 to 22 turns there): stages 0 to 8 are held to the cap, stage 9 to the cap plus the reserve. A run with no turn left for a stage stops at once with a `budget: the run's turn budget is used up ...` line and `stop_detail.kind` `turn_budget`, instead of visiting the stage four times with none. An approved architecture change request adds no turns.
- **Turns set aside at stage 9 (brief 420).** The Designer writes the bring-up files and the Verifier then writes the board test. When the visit begins, 15 turns, or what the stage and the run have left if that is less, are set aside for the Verifier (`Meter.keep_back`), and only its calls draw on them. A Claude Code call can be charged more turns than it was allowed ([claude_code_arm.md](claude_code_arm.md)), so the Designer's call can still pass its limit; it can no longer use the Verifier's turns. No limit is higher. In that case the run's total can pass its cap by the overshoot plus at most these 15. Stage 2 still has the overshoot: its reserve is a limit on what a call is given, not on what it is charged.
- **A stop is kept (brief 420).** A stop set during a visit (a budget, a fault, a refusal) is the run's stop: the end of the visit writes through `run.keep_stop`, which never replaces one with `done`. Before, a run whose last stage was cut by the turn budget and had no failing gate was recorded as `done`, with `clean_stop` true.
