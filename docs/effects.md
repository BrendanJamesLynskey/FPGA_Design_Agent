# What a run may do, what it can reach, and what it records

This page is for the next person who changes a tool, a gate or the way a run starts a program. The permission modes are in [agent_core.md](agent_core.md);
this is the rule underneath them.

## Every tool has an effect, or it does not run

A call to a tool with no rule is refused (`no-rule`), and so is any tool of an agent run whose permission record is missing or unreadable
(`no-run-policy`). A tool server you start yourself for your own client has no run, so say so: `python -m agent.mcp_server --design ... --by-hand`.
`FDA_DEFAULT_DENY=0` restores the older behaviour, where an unlisted tool ran.

| Effect of a call | Tools |
|---|---|
| reads only | `axi_program_check`, `check_constraints`, `debug_query`, `design_analysis`, `eye_scan`, `gt_plan`, `latency_budget`, `latency_path` (with `refresh` it runs a simulation), `list_files`, `read_file`, `report`, `report_digest`, `rw_status`, `spec_items` |
| writes the run's own notes and derived records | `bus`, `check` (what it launches is checked where it launches), `debug_plan`, `doc_crossread` (calls a model: its cost is under the run's budget, not under a permission), `gates`, `stage_note` |
| edit design files | `write_file` |
| run a simulation or an open-source tool | `axi_simulate`, `compile_firmware`, `eqy_check`, `formal`, `lint`, `mutate`, `oss_synth`, `simulate` |
| run Vivado | `build`, `rw_place_chain`, `rw_referee`, `rw_relocate_block`, `rw_route` |
| use the knowledge bank | `board_constraints`, `ip_lookup`, `load_skill`, `search_docs`, `skill_excerpt`, `skill_index` |
| board actions | `program`, `bringup`, `axi_board_run`, `debug_capture` |
| drive a lab instrument | `drive_instrument` |

The table lives in `agent/core/permissions.py` (`tool_class`) and `agent/tests/test_395_default_deny.py` fails when a registered tool is missing from it.
`agent/tests/test_395_surface.py` lists what each role is really offered at each stage, on both harnesses.

## Host tools are sealed

Every program a run starts on this machine (simulators, Yosys, Vivado, Quartus, board-check code) starts under a Landlock allow-list
(`flow/seal.py`): the system and tool folders and the repository's code to read, the design, `build/` and a private temporary folder to write.
It cannot open the rest of your home folder, `.env`, `runs/` of other runs or the benchmark folders.

**The `rm` stand-in.** A Claude Code session puts its own `rm` first on PATH, in `~/.claude/rm-guard/`. It is a safety device and stays in use:
both seals let that folder be read and run, never written, and only when it is on PATH. The rest of `~/.claude` stays refused. Any other folder
on PATH that a seal refuses is named in one warning at the start of the run. `flow/run_vivado.sh` stops when an old build folder cannot be
removed or moved.

**Vivado and Quartus settings.** Both run init scripts from their folder in your home at every start, so a sealed tool is never given yours: each
start gets a home of its own (links to the real one, so everything else is where it was) with empty `.Xilinx` and `.altera.quartus` folders that
hold only your licence files. What it writes there goes away with it. A setting or a board file you keep in those folders is therefore not seen by a
sealed tool. The same rule covers the sealed benchmark-style runs of `tools/sealed_run` (one private home per run).

**A path named in a command or a tool script** (a yosys script lists its sources) is granted only if its real path, links followed, reaches none of
`~/.ssh`, `~/.config`, `~/.claude`, an `.env` file, `benchmark_private`, or `runs/` outside the run's own design.

| | |
|---|---|
| turn it off | `FDA_SEAL_HOST_TOOLS=0` (every run then says it is unsealed, on stderr and in the audit log) |
| a tool kept somewhere unusual | `FDA_SEAL_RO=/path[:/path]` to read, `FDA_SEAL_RW=` to write |
| a kernel without Landlock (before Linux 6.2) | the same warning on every run |
| prove a real Vivado build under it | `python -m flow.seal vivado-check designs/t1_dimmer_counter` (a Vivado run: take a heavy slot first) |

What it does **not** cover, so do not read it as more:

- A daemon reached over a socket (docker, the user's systemd manager) can start a process outside the seal.
- **File names under the repository can be listed at any depth, `benchmark/` included** (their contents cannot be read). Python needs to list the
  folder it imports from.
- `stat` still works on any path, so a program can learn that a file exists.
- A tool the harness starts itself (checks, standards, proofs, VHDL elaboration) may also read the system temporary folder, where the harness puts its scratch files.
- `flow/mutate.py` is not sealed (it takes the machine's lock and starts containers; with `FDA_ALLOW_HOST_SANDBOX=1` its model-written benches run on the host).
- The firmware compiler runs in its container; with `FDA_FW_HOST=1` it runs on the host, unsealed. `flow/softcpu/synth.py` is not sealed.
- The scorer that `python -m agent example` and the repro tools run reads the benchmark folders, so it is not sealed although it simulates the model's RTL.
- The repository's git data is readable (the build records its commit).

`agent/tests/test_395_seal.py` classes every file of `agent/` and `flow/` that starts a program; a new one fails it until it is classed.

## Effects by what may be repeated after a crash or a resume

| Class | Effects | After an interruption |
|---|---|---|
| rebuildable | simulations, lint, formal, synthesis, implementation, reports, derived records under `build/` | run again freely |
| reconcile first | design file writes (the stage snapshots say what was there), programming the board and board register writes (the hardware approval is bound to a bitstream hash and used once), lab instrument output, model calls (money already spent is on the meter) | look at what is recorded before doing it again |
| never repeated by the run | eFUSE, BBRAM, flash and boot media writes; anything a never-rule names | refused in every mode |

## What is recorded

- `state["history"]` is appended to and never rewritten. What routing learns about an entry later is appended to `state["routes"]`; `agent.graph.history.view`
  gives both (`FDA_APPEND_ONLY_HISTORY=0` restores the rewrite).
- Before a run stops to ask for a review or the programming approval it writes `waiting.json` in one rename: the status, the visit and the bitstream hashes
  shown. An approval binds to those hashes, so a bitstream replaced while the run waited is refused at programming (`FDA_WAITING_RECORD=0`).
- Connections that are checked where they are received, each with a cut test in `agent/tests/test_395_cut_links.py` (`FDA_LINK_CHECKS=0`): the
  traceability record to its gate, the gate to the router, the approval to programming, an interview answer to the specification, a skill load to the
  audit log, the fresh-stimulus regrade to the run record.
