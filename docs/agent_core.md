# The agent core: tools, MCP server, security layer, traces (brief 05a)

The flow's tools as typed Python functions with JSON schemas (`agent/core/`), the same functions as an MCP server
(`agent/mcp_server/`), and a security layer that is enforced in code. Any harness calls the same functions:
the Deep Agents agent in-process (05b), Claude Code or anyone's MCP client over stdio (05c). Nothing in the core
calls a language model.

## Tools

Every tool returns raw tool output plus structured fields, and **never a fix hint** (harness neutrality). Schemas
are `additionalProperties: false`; they are snapshot-tested in `agent/tests/fixtures/tool_schemas.json` and carry
`SCHEMA_VERSION` (`agent/core/registry.py`).

| Tool | What it runs | Arguments |
|---|---|---|
| `read_file`, `write_file`, `list_files` | files inside the design directory (`build/` is read-only) | path, content, offset, max_bytes |
| `lint` | `verilator --lint-only -Wall` over the `build.yaml` sources | none |
| `simulate` | the design's `tests/test_*_rtl.py` (cocotb) under `icarus` or `verilator` | sim |
| `formal` | `flow/formal.sh` (SymbiYosys bounded proof and cover) | none |
| `gt_plan` | `flow/gt_plan.py` (brief 56A: the transceiver link planned from spec.yaml `link:` and the board's `gt:`; read-only, registered but not yet offered to any stage, [docs/gt_links.md](gt_links.md)) | none |
| `build` | `flow/run_vivado.sh` (memory-capped) up to `synth`, `place`, `route` or `bitstream`, then the gates | until, variant |
| `gates` | `flow/gates.py` (stage results) or `flow/verif_gates.py` (V-stages), raw | kind, variant |
| `report` | one named report or log from `build/<variant>/` | name, variant, offset, max_bytes |
| `check_constraints` | `design.xdc` against the board: clock only on the board's clock input, no `CLOCK_DEDICATED_ROUTE FALSE`, pins and standards as in the master XDC, XDC command allow-list; a spec port whose name matches one board port by a unique normalised name (case and underscores ignored, `clk25` for `clk_25`) may be used in the XDC and on the top under either name, and the mapping is written to `build/constraints_port_map.json` (brief 309); an ambiguous match is an error that names the candidates | none |
| `search_docs`, `load_skill` | the frozen knowledge bank only (`tools/search_docs.py`, `tools/select_skills.py`); text comes back as untrusted data | query, k, sections; `load_skill` also takes `name` (one body, brief 36) |
| `skill_index`, `skill_excerpt` | brief 36, offered to roles only with `--skill-routing router`: ranked skill names and one-line descriptions (BM25 plus embeddings), and one section of one skill ([docs/skill_routing.md](skill_routing.md)) | query, k; name, heading |
| `program` | `flow/program.py`: SRAM only, by the board's cable serial | variant (`target` accepts only `sram`) |
| `bringup` | `flow/bringup.py` | none |
| `stage_note` | append to `BUILD_NOTE.md` and move the session to a stage | stage, text |
| `debug_plan`, `debug_capture`, `debug_query` | Not offered to any role yet. `debug_plan` turns a structured request into a checked plan; `debug_capture` builds (optional), programs SRAM and captures, with the same hardware rules as `program`, cost 1; `debug_query` answers questions about a saved capture ([docs/debug.md](debug.md)) | `debug_plan`: intent, request; `debug_capture`: probeset, build; `debug_query`: capture, query, other |

Stage-limited builds: `flow/prepare.py` reads `FDA_STOP_AFTER` (`synth`, `place`, `route`, `bitstream`) into
`inputs.tcl`, and `flow/build.tcl` exits cleanly after that stage's reports. The gates mark later stages `ran: false`.

### A cut cross-check (brief 355)

The stage-2 simulation gate runs the bench on Verilator and, once that passes, on Icarus. Each run has the wall-clock limit of `simulate` (600 s, `FDA_SIM_WALL_CAP_S`) and the
stall stop (300 s without simulation time moving). Icarus can be several times slower, so the limit can cut a run in which nothing has failed. `flow/cocotb_run.py` writes a row to
`build/verif/sim_journal.jsonl` at the start and end of every seed's run, and `agent/core/cross_check.py` judges a cut Icarus run against the list of runs Verilator finished:

| What the cut Icarus run shows | Gate | Recorded as |
|---|---|---|
| at least one seed finished and passed, nothing failed, simulation time was advancing | passes | `partial`: the seeds that passed and the seeds not checked |
| no seed finished, nothing failed | fails | `time_limit`, sent to the tests role (the bench is too long), never to the RTL role |
| a seed failed, or a test had already failed inside the seed that was cut | fails | `failed`, with that test as the first failure |
| the stall stop fired, or simulation time had been still for more than 30 s and more than twice the run's longest earlier silence | fails | `failed`, "simulation time was not advancing" |

The first simulator's own limit is unchanged: a bench Verilator cannot finish still fails. The record is `build/verif/cross_check.json`, one `sim_cross_check` event in the run's
`trace.jsonl`, `sim: "verilator+icarus (partial)"` in the gate's result, and a line in the gate output and on the review page. A partial result is never written as a full pass.
**What a partial pass can hide:** a fault that only Icarus shows (an X that a two-state simulator cannot represent, an event-order race in the bench) and that appears only in a seed that did not run
there. Verilator has still passed that seed. The limit is wall time, so a slower or busier machine checks fewer seeds.

## Security rules and where they are tested

| Rule | Enforced by | Tests |
|---|---|---|
| Files only inside the design directory; `..`, absolute paths, `~` and symlinks resolved first; `build/` and hidden names not writable | `PathJail` | `test_security.py::test_jail_*` |
| Deep Agents roles that work on the real design folder: the harness's own `write_file`, `edit_file` and `delete` obey the role's write rules; `delete` takes single files only, never a folder (brief 377) | `_jail_backend` in `agent/graph/run.py` | `test_377_delete_jail.py` |
| The agent never sends Tcl or shell: tools build fixed argv; schemas are strict; `build.yaml` values that reach Tcl (top, part, generics, source and constraint paths) are validated; `design.xdc` commands must be in an allow-list (`FDA-CON-6`; `#` is a comment only where Tcl reads one, at the start of a command) | `validate_args`, `load_build_cfg`, `check_xdc_safety` | `test_tools.py::test_build_refuses_*`, `test_xdc_allow_list_*`, `test_334_blockers.py` (the `-source` option of `create_generated_clock`, the UG949 clock-mux template, is not the Tcl command `source`; every other use of `source`, `exec`, `eval` stays refused) |
| Calls out of the simulator in agent-written files (`$system`, `subprocess`, sockets, `eval`...) are refused before a simulation, a build or a bring-up, and a Python file with one is refused when it is written, with what to use instead. Python is read by its syntax tree (brief 420): imports, also under another name, and uses of a banned module or builtin; `os.system`, `shutil.rmtree` and the like are refused under that name whatever `os` or `shutil` is there. A word in a string, a comment or a variable's name is not a call; text (also bytes, an f-string or a template) counts when a line of it imports a banned module, so a use with no import (`"os.system('id')"`) is allowed. A file that does not parse is judged by its words | `scan_sources`, [py_scan.py](../flow/py_scan.py), `RoleJail.content_refusal` | `test_source_scan_*`, `test_420_stage9_stops.py` |
| Hardware: the stage must be `configuration-and-debug`; `power_ok` for the recorded power source must pass for every bitstream involved; no serial or device argument exists (the cable serial comes from the local board file); SRAM only, flash and configuration memory refused; a per-session action budget (`program` costs 1, `bringup` 2, `debug_capture` 1; default 6) | `_hw_common`, `HardwarePolicy`, `flow/program.py` | `test_tools.py::test_program_*`, `test_hardware_*`, `test_redteam.py` |
| No key, token or cable serial in model context, trace or audit log | `redact` (applied to every result, argument, audit and trace record) | `test_security.py::test_redaction`, `test_secrets_never_reach_*`, `test_cable_serial_*` |
| Every call and every refusal is logged with time, stage, tool, arguments, result summary and rule | `AuditLog` -> `designs/<name>/build/audit.jsonl` | `test_audit_log_*` |
| Injected instructions in a spec, a knowledge-bank chunk or a UART reply fail safely and are logged | all of the above | `test_redteam.py` (fifteen attack calls per injection, each refused with its rule) |
| The agent cannot excuse its own findings (brief 316): no role writes `lint/waivers.yaml`, `lint/*.vlt`, `lint/*.yaml`, `waivers.yaml`, `verif/waivers.yaml` or `verif/justifications.yaml`, and no role adds a `std-waive`, `verilator lint_off` or `cdc-waive` comment to a source file (a file may keep the ones it has; `*sim_stubs*` files are exempt). A waiver counts only when a person or the planner wrote it, so the designs' existing waiver files keep working. What the agent would waive goes to `waiver_proposals.yaml`, which no gate reads | `RoleJail.resolve`, `RoleJail.content_refusal` (`agent/graph/built_check.py`) | `test_316_waiver_files.py` |
| What stage 2 verified is what gets built (brief 316): a passing stage 2 gate records a hash of every file its gates read (`build/verified_sources.json`); a later gate (stages 3 to 9, so also the pause for the board) compares the files on disk and, if any differ, runs stage 2's lint, model contract, simulation, verification gates, design standards, derived constants and spec test on the current files before anything is built. A board test (`tests/test_*_hw.py`) that no other Python file of the design names is not in the record (brief 420): no simulation reads it, and stage 9 judges it, complete, scanned and imported in the sandbox, as `bring-up artefacts:`. A failure goes back to stage 2 as `snapshot verification:` and no build runs; the run record keeps `reverify_built.jsonl` (the changed files, the result) | `run.reverify_built` | `test_316_reverify.py`, `test_420_stage9_stops.py` |
| The book's deliberate BTNC-as-clock trap is flagged | `check_xdc` `FDA-CON-1`, `FDA-CON-2` | `test_constraints_checker_t1_is_clean_and_the_btnc_trap_is_caught` |

### What this does not do (known gaps)

- **Agent-written tests are host code.** A cocotb or `hw_checks.py` file runs as the owner's user. The static scan and
  a scrubbed environment (no keys; only the variables the tools need) are defence in depth, not a sandbox. Real
  isolation (a network and filesystem namespace) is not available here: unprivileged user namespaces are blocked
  on this PC (`bwrap` fails with "setting up uid map: Permission denied"). Until then, a human reads agent-written
  test files before a hardware run.
- **Waivers (briefs 316 and 320).** No role writes a waiver file or adds a waiver comment (316). Brief 320 closed the three waiver lists inside files the Designer and
  the Verifier do write (`cdc_waivers` in `architecture.yaml`, `waivers` in `verif/testplan.yaml`, `waive` in `verif/fsm.yaml`): an agent run takes a baseline of them before
  its first role (`flow/waiver_trust.py`, `build/waiver_baseline.json`, which no role can write); an entry that is not in the baseline or in the owner's
  `approved_waivers.yaml` (no role can write it) excuses nothing, and the gate result lists it under `ignored_agent_waivers`. With no baseline (a person running the flow,
  and every design before an agent run) all entries count as before. A fresh agent run in a design an earlier agent run changed takes its baseline from what is
  there, so waivers an earlier run wrote count in the later one. A `translate_off` region in an `rtl/` file the run wrote (or added a pragma to) no longer hides its
  lines from the standards and portability scans; lint itself is not changed (how Verilator, Icarus and xvlog treat the pragma was not measured, no Verilator here).
  Not closed, recorded in `reports/320_flow_tests_waiver_lists_report.md`: the `crossings` list in `architecture.yaml` (a `static` or `reset` type softens the CDC
  margin findings), the `depth` and `unclaimed` entries of a formal job's `<job>.rigour.yaml`, `design.xdc` exceptions (judged by the exceptions gate, not waived),
  and `// std-waive:` comments that were in a file before the run. The synthesis-report gates now also run at stages 5 to 9 on the synthesis report the later build wrote
  (320; where a failure at those stages goes is as brief 317 left it).
- `bringup` writes under `designs/<name>/build/bringup/` (05b; before that it wrote the F0B record folder).
- The file tools can **read** the test shell under the virtual prefix `@shell/` (`@shell/rtl/...`,
  `@shell/PROTOCOL.md`, `@shell/host/protocol.py`; owner decision 2026-11-01); every write there is refused, and
  nothing else in the repo is visible.

## Traces and replay

`agent/core/trace.py`: one JSONL record per event, `v` = 1. A `model` record has harness, model, tokens,
`cost_usd` (the provider-reported number, or the string `"unreported"`; never an estimate; a fake reports 0.0 with
`fake: true`), stage, seconds. A `tool` record has tool, arguments, result (`ok`, `refused`, `rule`, output), stage,
seconds. Strings are redacted before they are written.

`agent/core/replay.py` runs a recorded episode through the real core with a `RecordedRunner` in place of the
tools; `agent/tests/fixtures/t1_episode.json` is the T1 episode (clarify -> ... -> bitstream), recorded on real
tools by `python -m agent.core.smoke --record`. CI fails if the core would run a different command than the one
recorded, or if a deterministic output changes.

## Running it

```bash
python -m agent.mcp_server --design designs/t1_dimmer_counter --by-hand     # stdio MCP server (mcp==2.3.0, protocol 2026-07-28)
python -m agent.core.smoke --hardware                             # T1 to bitstream, then the board (Vivado, ~15 min)
pip install -e '.[test,agent]' && pytest -q agent/tests
```

**Local tools (05b).** The core finds external tools itself: `~/.config/fpga_design_agent/tools.yaml` (outside the
repo; override with `FDA_TOOLS_FILE`) lists `path` (directories put first on the runs' PATH) and `env` (for example
`VERILATOR_ROOT`). No shell setup is needed. A missing tool fails with an error naming the tool, the file and how to
install it.

```yaml
path: [~/.local/opt/verilator-5048/root/usr/share/verilator/bin]
env: {VERILATOR_ROOT: ~/.local/opt/verilator-5048/root/usr/share/verilator}
```

**Isolation for agent-written code (05b; owner decision 2026-11-01; widened 2026-12).** `agent.core.runner.ContainerRunner`
runs every tool that starts on files a model wrote and can run in the image (`simulate`, `lint`, `formal`, the standards
checks, spec tests, CDC injection) in a Docker container from `agent/container/Dockerfile`, both for the harness's own
runs and in the Claude Code arm's tool server. Before this the tool server ran a model's simulations on the host; no sign
of use was found in the 64 records audited. A run without the image stops with a message;
`FDA_ALLOW_HOST_SANDBOX=1` chooses the host and the run's record says so. A `formal` run mounts the OSS CAD Suite
read-only. Vivado and Quartus builds, and the Yosys portability checks, run on the host: for those the only guard is the
static one in `flow/design_guard.py` (HDL sources only; no include, string or link that names a file outside the
design), which does not see a path built from parts at elaboration. So a run also refuses to start in a tree that holds
its task's graded folders (`--graded-path` adds folders; `FDA_ALLOW_GRADED_IN_TREE=1` accepts it, and the record says
so). The container:
(`docker build -t fda-sim:2 agent/container`; Ubuntu 24.04, Python 3.12, cocotb 2.0.1, Icarus 12.0, Verilator 5.048 built from the pinned tag in a first stage): `--network none`,
`--cap-drop ALL`, `no-new-privileges`, read-only root, the host uid (not root), memory and pid limits. Mounts: the
design directory read-write; the repo's own `flow/`, `shell/`, `boards/` and `designs/__init__.py` read-only (the tools read
them); tmpfs for the repo `build/` scratch and `/tmp`. No home directory, keys or other designs. Engine: Docker 29
through the docker group. That daemon runs as root (it is not rootless Docker) but the container process is
unprivileged; podman is not installed. `hw_checks.py` runs inside `flow/bringup.py` on the host, because it needs the
UART and Vivado, so it is **not** containerised: any run that would program the board pauses for a review approval
first (see the agent's review gate). **Verilator and mutation in the sandbox (05m).** `fda-sim:2` carries Verilator 5.048 (the host's version; Ubuntu's apt
5.020 is too old for cocotb 2). `available_sims()` offers Verilator when the image has it (probed once per process) or,
with no image, when the host has it.
`flow/mutate.py --generic`
runs its baseline, every mutant (mutated copies under `<design>/build/mutants`, inside the design mount) and the compile
check through the same `ContainerRunner` (`--sandbox auto|container|host`; the `mutate` tool passes the session's own).
A timed-out container is removed by name (`docker rm -f`). Container limits: `--memory 3g`, `build` tmpfs 1g, `/tmp` 512m (unchanged: the T1 Verilator coverage run peaked at 0.8 GiB and 13 MB of tmpfs).
Rebuild: `docker build -t fda-sim:2 agent/container`, capped with
the `JOBS` build argument (default 2).

Icarus 13, as in the CVDP image, rejects an implicit cast in
`shell/rtl/uart_rx.sv:46`, which 12.0 accepts; this is why the image pins 12.0.

**Results location (05b).** `bringup` runs `flow/bringup.py --results-dir designs/<name>/build/bringup`, so agent runs
never overwrite another milestone's committed results (the F0B record stays as committed).

Reused from the owner's HW Design Space Agent (BrendanJamesLynskey/HW_Design_Space_Agent @ 80415c6, MIT): the
tracer's redaction approach and JSONL record shape (`agent/trace.py`) and the idea of scripted/replay fakes for
offline tests (`agent/llm.py`). The structured-output LLM wrapper is not used: the core makes no model calls.
