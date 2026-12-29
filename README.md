# FPGA Force

**Models can write the RTL. The hard part is knowing what to build, and proving that it's right. FPGA Force is aimed at requirements capture and verification.**

An agentic FPGA design environment: from a plain-English request to a checked bitstream. It was developed as the
FPGA Design Agent; the repository and the Python package keep that name. Site: **[fpgaforce.vercel.app](https://fpgaforce.vercel.app)** (built from [site/](site)).

Describe a block in plain English. FPGA Force interviews you about what you left out, writes the spec, a model, the tests and
the SystemVerilog, and drives the simulators and the vendor tools to a bitstream for an AMD FPGA board, checking every stage with gates run by code. The models write the tests that several of those gates run, and a model has played
the customer in every measured run.

**How this project can add value to a model.** Capable models can already write and build FPGA code. A forward-deployed
engineer (FDE) sits with the customer and turns what they want into something that can be built. FPGA Force acts as a specialist FDE for FPGA development: the aim is that the right
thing gets built, and that the engineer using it can see that it was.

- **Requirements:** FPGA knowledge, used to question the request until the specification can be read only one way.
- **Verification:** checks that test whether those requirements were met, kept with them throughout.
- **Validation:** the engineer confirms that the checks test what was wanted.

That is the aim. It does not work reliably yet, and a design that passes the agents' own checks can still be wrong. [What it aims
at](https://fpgaforce.vercel.app/why.html#aims) says what exists for each part and what is not shown. It has not been shown to beat a general coding agent on a strong model; that comparison has not been run yet.

<details>
<summary>More on what it does and how runs are checked</summary>

**What it does.** Describe a block in plain English. Language-model agents interview you about what you left out, write
the spec, a model of it, the tests and the SystemVerilog, then drive the simulators and the vendor tools through synthesis
and place and route to a bitstream, stage by stage in the order of AMD's UltraFast design methodology, and the flow can test it on a
board (a Digilent Nexys A7-100T, Artix-7, or an AMD KR260; the December agent-built design that passed its checks ran on the KR260). Every stage ends in a gate run by code, not by a model; inside the loop the gates run
the agent's own tests. On benchmark tasks a run is scored only by hidden tests written against an independent model of
the spec and checked by mutation testing, never by the agent's own tests. A controller in code picks the next stage. The
run always stops for a person before anything touches the board; review of each stage's result is opt-in (`--review on`,
off in every recorded run), and otherwise the spec counts as signed off once no question is left open.

</details>

## How a run goes

1. **Interview.** The agents ask what the request left out and write the spec, for the engineer to agree. The [Navigator](navigator/README.md) asks
   [short questions with choices](docs/ask_form.md); no design had been built from that form when this was written. In every measured run a model stood in for the engineer.
2. **Design.** An architecture, then a golden model (from the spec alone) and the SystemVerilog, written by separate agents.
3. **Check.** Simulation against the model, lint, deliberate bugs that the tests must catch.
4. **Build.** The vendor tools, in the stages of AMD's UltraFast methodology, each stage ending in a gate run by code.
5. **Board.** A bitstream, a test script for someone who did not design it, then the run stops for a person before anything is programmed.

The stage list with its gates is in the [methodology](docs/methodology.md); the picture is the site's [How it works](https://fpgaforce.vercel.app/how.html) page.
The flow was proven first, by hand on one small design ([T1](designs/t1_dimmer_counter)), before any model touched it.

## What has been measured

A fixed set of 34 runs, unattended, with Claude Sonnet 5.5: six designs run three times and sixteen benchmark tasks run once. These are development
tasks, not held-out ones. The set has been run twice, the second time on a later version of the agent (finished 23 and 25 December 2026).

| | First round | Second round |
|---|---|---|
| Passed every one of the agent's own checks, with a bitstream that meets timing | 25 of 34 | 25 of 34 |
| Benchmark tasks that passed those checks and every hidden test | 7 of 16 | 6 of 16 |

The second round showed no gain. The first is given as scored again after two scoring faults were mended; it was first published as 24 of 34 (95 %
Wilson interval 53.8 to 83.2 %) and 5 of 16 (14.2 to 55.6 %) ([first round](results/333_rate_baseline/README.md), [second round](results/361_rate_round2/README.md)). Some hidden tests have since been corrected: with
them the last row would be 6 and 5 ([what was corrected](results/419_hidden_specs/README.md)). The hidden tests have been public since 3 November 2026, so a
model may have seen them in its training. Time, cost and every run are on the [results page](https://fpgaforce.vercel.app/results).

On the board, a reference design built by a general coding agent (not by FPGA Force) passes all its tests ([bring-up on hardware](docs/project_details.md#bring-up-on-hardware)).
One agent-built design passed its board checks on the KR260 on 21 December 2026: 34 of 34 register-bus checks. That is
one design and one run, the checks are the agent's own and shallow, and it was started with the agent's bring-up command
directly, not through its resume ([record and caveats](results/341_board_bringup/README.md)).

<details>
<summary>Earlier results, kept as history (November 2026)</summary>

An older, separate set (6 to 9 November 2026): on 11 development tasks, 13 of 21 runs with Anthropic's Claude Sonnet
(`claude-sonnet-5-5`, through Claude Code) passed every hidden test. In 6 more the agent's own checks passed and the
hidden tests failed (an "escape"), each time because it read the spec differently from the test author
([results](https://fpgaforce.vercel.app/results), from `results/course/*/run_*.json`). It uses different tasks and
measures from the December set, so the two are not comparable.

The first agent-built design programmed onto a board (November, a short trial run of the Deep Agents harness on the small
LED-dimmer design) passed its serial-link tests (3 of 3) and failed its logic-analyser captures
([record](results/f2/agent_luna_05c2_run7_bringup.json)).

</details>

## What is not yet shown

There is no held-out score. Development tasks are the ones used to find and fix faults,
so their results are a record of the work, not a measure of how the agent does on new tasks. The first held-out
evaluation (`eval-1`) was stopped on 2026-11-09 before any result was analysed. 14 tasks of the first benchmark and course tier and 10 of the benchmark's second version are kept aside (held-out tasks, never used while the agent is built). One attempt on the first group was started and stopped: nothing from it is reported, and it spent one of the two fair uses a held-out set has here.

## Try it

These need no access key and call no model:

```bash
python -m agent doctor        # what this machine is missing, with the command that fixes each item
python -m agent models show   # which models a run would spend on (makes no call)
python -m agent --help        # the commands
```

Running the agent needs an access key, the private prompts and a signed-in model route; the key gate is explained in
[access and private parts](docs/access_and_private_parts.md). A run is `python -m agent run <spec.md>`; the options are in [docs/agent.md](docs/agent.md).

<details>
<summary>Which command for which job</summary>

| You want to | Command | Know first |
|---|---|---|
| to know what this machine is missing before a first run | `python -m agent doctor` (no key) | names each missing prerequisite with the command that fixes it (agent and graph extras, the access key, the private prompts path and its pin, the `fda-sim:2` image, Vivado, tool versions) and exits 1 while something the agent cannot run without is missing; never prints the key; the prompt manifest is compared with the pin only when a valid key is present ([agent/newcomer.py](agent/newcomer.py)) |
| to see which models a run would spend on | `python -m agent models show` (no key) | prints the table and where each value came from; makes no call (`models check`, and `--probe`, need the key) |
| a command's options | `python -m agent <command> --help` (no key) | on an install without the agent extras the help is a short command table, with the install line |
| find a block in the IP library | `python -m agent ip search "<what you need, in words>"`, then `python -m agent ip show <entry>` (also `python3 -m flow.iplookup search ...`, no key) | matches by meaning, needs two matching words, and answers "nothing fits" with the near misses labelled as such; costs are measured on the Artix-7 only; SystemVerilog only, no FIFO (use AMD's XPM); `ip use` is the owner's command and adds a frozen component to an existing `project.yaml` ([docs/ip_lookup.md](docs/ip_lookup.md)) |
| compare the measured variants of an IP block | `python3 -m flow.ipvariants --search <words>`, then `python3 -m flow.ipvariants <entry> --budget dsp=0` | plain Python, no Vivado; costs are measured on the Artix-7 only ([docs/ip_variants.md](docs/ip_variants.md)) |
| a review of RTL you wrote | `python -m agent review <design-dir>` (`--no-judge`: the check suite alone) | read-only; no synthesis or simulation is run, so it reasons about the tests rather than running them ([docs/review.md](docs/review.md)) |
| options to improve an existing design | `python -m agent improve <design> "<request>"`, `--analyse-only` first | reads existing reports only: with no `build/base` or `evidence` reports it has no timing or resource facts ([docs/strategy_options.md](docs/strategy_options.md)) |
| a change to a design the agent made | `python -m agent resume <design-dir> "<change>" --dry-run` | the dry run prints the class, the entry stage and the words that matched. Classes and entry stages: area, latency, retarget 1; language, mapping 2; fmax, power 3; plus spec 0, arch 1, rtl 2, constraints 3, timing 6, board 9. A request that matches no class is a question, not stage 0 (`resume` exits 2 and asks); a documentation-only request is never guessed, so pass `--kind docs`. The earliest match wins, so "lower the latency but keep the interface" goes back to the spec (stage 0): split it or pass `--kind latency`. A bare "200 MHz" is a clock change (stage 3), but with a closure word ("close timing at 200 MHz") it is stage 6. `--kind` and `--from-stage` override ([agent/graph/pickup.py](agent/graph/pickup.py), [results/149_goal_kinds](results/149_goal_kinds/README.md)) |
| a goal with a number (LUTs, Fmax, power, latency) or a new part, on a design the agent made | `python -m agent revise <design-dir> --goal "lut<=700" [--retarget <part\|board>] --dry-run` | a goal is `<metric>[.<name>]<op><number><unit>`: the direction is fixed by the metric (`lut`, `ff`, `bram`, `dsp`, `power`, `latency` take `<=`; `fmax` takes `>=`), `=` is refused, and a bare number is an error where a unit is needed (`fmax` MHz or GHz, `power` W or mW, `latency` clk). A goal the committed, fresh measurement already meets re-runs nothing ("met by evidence": one build's number, not a promise for another seed; power is Vivado's estimate; fmax only if the build was timed at that clock). Otherwise area and latency enter at stage 1, fmax and power at 3; a retarget inside one device family at 3, to another family at 1 (planned in dry runs only, no live retarget run yet). The goals go into the run's copy of `spec.yaml` (`goals:`), never the source design; the closure loop, the latency loop (`--goal`) and the trace matrix read the same block ([agent/graph/goals.py](agent/graph/goals.py), [agent/graph/revise.py](agent/graph/revise.py), [results/159_typed_goals](results/159_typed_goals/README.md)) |
| a VHDL design | `python -m agent run <spec.md> --hdl vhdl`, or `python -m flow.vhdl lint rtl --top <top>` | VHDL-2008 through GHDL; the test shell stays SystemVerilog ([docs/vhdl.md](docs/vhdl.md)) |
| know which checks read a VHDL design | `python -m flow.sources <design-dir>` (`--help` lists the traps) | plain Python, read-only; a check that cannot read VHDL is PARTIAL or NOT RUN with "no reader for .vhd", never a clean pass; the CDC injection run fails closed on a VHDL crossing ([docs/vhdl.md](docs/vhdl.md); measured in [results/153_vhdl_parity](results/153_vhdl_parity/README.md)) |
| see whether the VHDL stage-2 fix changed the end-to-end agent | [results/167_vhdl_rerun](results/167_vhdl_rerun/README.md) | 6 Haiku runs, none passed; 5 stopped at stage 1 on a VHDL `build.yaml` glob before the fix could act (inconclusive) |
| a Vivado build of a design directory | `flow/run_vivado.sh designs/<name> base` | local Vivado 2026.1 only; then `python -m flow inspect designs/<name>` opens the checkpoints ([flow/README.md](flow/README.md)) |
| the project in a browser | `python -m navigator` | needs the access key; local only (127.0.0.1); prints a one-time address ([navigator/README.md](navigator/README.md)) |
| everything else (`run`, `resume`, `document`, `review`, `models check`, `latency`, `improve`, including `improve --choose --dry-run`) | the same commands | exit status 2 with one line naming `FDA_ACCESS_KEY`; measured in [results/157_newcomer_cli](results/157_newcomer_cli/README.md) |

</details>

<details>
<summary>Run the tests and rebuild a design</summary>

Simulation, lint and the Python tests (what CI runs):

```bash
python3 -m venv .venv && .venv/bin/pip install pyyaml pyserial pytest cocotb==2.0.1   # plus iverilog (apt)
.venv/bin/python -m pytest -q                                   # models, gates parser, host driver, cocotb
designs/t1_dimmer_counter/tests/run_mutants.sh                  # every deliberate bug must be caught
flow/lint.sh                                                    # needs Verilator
```

The bitstream is local only (Vivado 2026.1 at `/opt/Xilinx/2026.1`, at least 7 GB of available memory):

```bash
flow/run_vivado.sh designs/t1_dimmer_counter both     # base, then the ILA build; gates run after each
python3 flow/summarise.py designs/t1_dimmer_counter --out results/<new folder>   # never over a committed record
```

Vivado does not run in GitHub Actions; its results are committed under `results/`. The agent's own prerequisites and the faster-Vivado and cloud options are in
[Project details](docs/project_details.md#reproduce).

</details>

<details>
<summary>Where things are in the repository</summary>

| Folder | What is in it |
|---|---|
| [flow/](flow) | the Vivado runner, Tcl flow, gates, lint, board bring-up and the checks |
| [agent/](agent) | the agent: tools, security layer, the stage graph, the role agents, access gate |
| [designs/](designs) | one folder per design: spec, model, RTL, tests, bring-up notes, handover |
| [ip_lib/](ip_lib/README.md) | the project's own IP library, each entry with measured costs |
| [arith/](arith/README.md) | the arithmetic library: spec, model, variants and proofs for each function |
| [boards/](boards) | board files and the catalogue of 20 boards |
| [benchmark/](benchmark/README.md) | the benchmark tasks, splits and tools |
| [results/](results) | committed build, bring-up and experiment records |
| [site/](site) | the showcase site (static, built from the records); which checks the measured runs ran is one table, [site/stand/what_ran.yaml](site/stand/what_ran.yaml) |
| [docs/](docs) | methodology, verification, the agent, the checks, the standards |
| [shell/](shell) | the on-board test shell: RTL, protocol, host driver, model |
| [knowledge/](knowledge/PACKS.md) | names, sizes and hashes of the private knowledge packs (no content) |

The full directory-by-directory list is in [Project details](docs/project_details.md#layout).

</details>

## Read more

| For | Go to |
|---|---|
| Why this agent is different | the site's [Why](https://fpgaforce.vercel.app/why.html) page |
| Which obvious ideas have been tried, and which have not | the site's [Have you tried ...?](https://fpgaforce.vercel.app/questions.html) page |
| What a good engineering team does that this follows, and the ideas not yet tested | [site/why/practices.yaml](site/why/practices.yaml) and [site/ideas/ideas.yaml](site/ideas/ideas.yaml), drawn on the site |
| How it was built, tested and improved | the site's [How it was built](https://fpgaforce.vercel.app/story.html) page; the measured lessons in [docs/agent_lessons.md](docs/agent_lessons.md) |
| The method and the stage gates | [docs/methodology.md](docs/methodology.md) |
| How the designs are verified | the site's [Verification](https://fpgaforce.vercel.app/verification.html) page; [docs/verification.md](docs/verification.md); [docs/verified.md](docs/verified.md); reusing a verified library block, off by default: [docs/reuse.md](docs/reuse.md) |
| Requirements to evidence | [docs/traceability.md](docs/traceability.md) |
| Boards | [docs/board_catalogue.md](docs/board_catalogue.md), [boards/SCHEMA.md](boards/SCHEMA.md) |
| Knowledge packs | [knowledge/PACKS.md](knowledge/PACKS.md) |
| The agent and its tools | [docs/agent.md](docs/agent.md), [docs/agent_core.md](docs/agent_core.md), [docs/effects.md](docs/effects.md) |
| The benchmark | [benchmark/README.md](benchmark/README.md), [benchmark/FROZEN.md](benchmark/FROZEN.md) |
| What changed and when | the site's [What's new](https://fpgaforce.vercel.app/changes.html) page |
| The status of every brief | [docs/status.md](docs/status.md) |
| Everything else that used to be on this page | [docs/project_details.md](docs/project_details.md) |

## Who designed what

Designed by Brendan Lynskey: the staged flow and its gates, the split between the agents that
write the design and those that write the tests, the hidden-test benchmark checked by mutation testing, the knowledge
bank, the board shell and bench, and the pre-registered evaluation method. The models write the specs, tests and RTL
inside it.

## Licence

All rights reserved (see [LICENSE](LICENSE)): the source is visible for review, and nobody may use, copy, modify, run or
distribute it without written permission. Until 2026-11-16 the repository was MIT-licensed; earlier commits remain
under the licence they were published with. Files from other people keep their own licences and are listed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) (for example `boards/nexys_a7_100t/Nexys-A7-100T-Master.xdc`, Digilent's, MIT,
with its licence alongside). The notice is plain words, not legal advice.

Access key, private prompts and the rule for changing a gate: [docs/access_and_private_parts.md](docs/access_and_private_parts.md).
