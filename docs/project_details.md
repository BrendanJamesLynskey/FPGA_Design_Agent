# Project details

The long sections of the front page [README](../README.md), moved here as written (brief 345) so that the front page can be short. Nothing was removed; the numbers and
the links are the ones the README carried. The status of every brief is in [status.md](status.md); the access key and the private prompts are in
[access_and_private_parts.md](access_and_private_parts.md).

## What the front page used to say first

The flow itself was proven first, by hand on one small design, with machine-checked gates, before any model touched
it (the first two milestones, F0A for the build and F0B for the board). Everything the agent produces has the same
shape as `designs/t1_dimmer_counter/`.

How the agent was built, evaluated and improved (a timeline, an experiment card for each test including the nulls and the stopped
evaluation, the method and the improvement loop): the site's "How it was built" page, source `site/story/story.yaml`, with the
measured lessons in [docs/agent_lessons.md](agent_lessons.md).

What makes this agent different, as a one-page summary in drawers (each a claim that opens to what it means, an example from this project with its numbers read from committed records, what it does not do yet, and a link to the deeper page): the site's "Why" page, linked first in the navigation and from the top of the home page, source `site/why/why.yaml` ([why.py](../site/why.py) -> `site/data/why.json`, [why_page.py](../site/why_page.py)); a deep link such as `why.html#verification` opens that drawer.
What changed in the agent since 23 November 2026, one drawer per change with its record and evidence: the site's "What's new" page, source [site/changes/changes.yaml](../site/changes/changes.yaml) (built by [site/changes.py](../site/changes.py)). The FPGA Force mark is [site/logo.py](../site/logo.py); the icons are made by [site/make_icons.py](../site/make_icons.py), the long pages' drawers by [site/drawers.py](../site/drawers.py), and the 237 screenshots of every page are in [results/237_site/](../results/237_site).

How the designs are verified (simulation, hidden tests, coverage, mutation testing, protocol checkers, formal proofs, clock domain crossing checks, static checks, the board and traceability, each with what it cannot find and its measured evidence): the site's "Verification" page, source `site/verification/verification.yaml`.

More boards (brief 95): the agent has a board file for 20 boards, each with a trust label (`documented`, `built` or `hardware`) computed from the evidence on
disk, a smoke design generated from the board's own pins, and a request that names a board (`python -m agent run <spec> --board "the PYNQ-Z2"`) picks its file:
[docs/board_catalogue.md](board_catalogue.md) (the table), [boards/SCHEMA.md](../boards/SCHEMA.md) (the file format and how to add a board),
[docs/demo_intake.md](demo_intake.md) (what to ask someone who wants a demo), [results/95_boards](../results/95_boards/README.md). Brief 213 repair feedback: [results/213_repair_feedback](../results/213_repair_feedback/README.md). Brief 239 stage-2 failure diagnosis and re-measure: [results/239_stage2_diagnosis](../results/239_stage2_diagnosis/report.md). Brief 217 repair memory and the check suite over MCP: [results/217_repair_memory](../results/217_repair_memory/README.md). Brief 253 live checks of the spec return (a role found no late gap; the planted path completes through resume): [results/253_spec_return_live](../results/253_spec_return_live/README.md). Brief 254 why no role raised a gap (the role jails refused `GAP_REPORT.yaml`), the boundary probe and FDA-CON-8 after a rewind: [results/254_roles_report_gaps](../results/254_roles_report_gaps/README.md). Brief 255 the gap-report note on every role call, the Clarifier's internal ports and a live check on a counter-limit seed (a role did raise reports, none about the seed): [results/255_gap_report_reach](../results/255_gap_report_reach/README.md). Brief 256 kept files refused by the role jail, an unobservable-corner rule for gap reports and a live pause on a role-raised gap: [results/256_kept_files_live_pause](../results/256_kept_files_live_pause/README.md). Brief 257 spec-return tidy-ups (a no-change answer is accepted, the kept-file lock lapses, a pause count, a neutral waivers file): [results/257_spec_return_tidy](../results/257_spec_return_tidy/README.md). Brief 259 an optional soak mode for stage 9 (on-chip random stimulus, a signature, mismatch triage; `--soak on`), built by hand on the p3 CRC engine with a board run plan: [results/259_soak_mode](../results/259_soak_mode/README.md). Brief 260 a deterministic width check on generated assertions (a select outside the port, a literal that does not fit, a bare port against a literal of another width; back-tested on every committed generation): [results/260_sva_width_check](../results/260_sva_width_check/README.md).

Design package (brief 174): one folder with `spec.md`, every board material (schematic, BOM, board file, XDC) and, optionally, an existing design to change in part;
`python -m flow.package ingest` writes `board_facts.yaml` (each fact with its source, hash and confidence) and lists conflicts with the board file. It found that the
KR260's PL Ethernet PHYs are TI DP83867, not Marvell M88E1111: [docs/design_package.md](design_package.md), pilots [packages/kr260](../packages/kr260/board_facts.yaml),
[packages/nexys_a7_100t](../packages/nexys_a7_100t/board_facts.yaml) and [packages/b58a_change](../packages/b58a_change/spec.md), [results/174_design_package](../results/174_design_package/README.md).

Showcase pages for projects built with the agent follow one template: [docs/showcase_pages.md](showcase_pages.md).
Every design, `ip_lib` entry and results folder is documented for the next engineer to
[docs/documentation_standard.md](documentation_standard.md) (brief 68): each design has one `handover.yaml` (the facts,
numbers filled from the records by code) rendered as `README.md` for people and a compact `AGENT.md` for the agent;
`flow/doccheck.py --check` enforces it in CI. The agent writes the same handover for its own work at the end of every run
and can pick older work up again from one (`python -m agent resume <design> "<change>"`): [docs/agent.md](agent.md),
with three recorded runs documented by the agent in [results/68_agent_docs](../results/68_agent_docs/README.md).
Verification and measurement rules from the low-latency-trading book backlog (brief 189; nine advisory checks, none a gate): conservation of frames, tail-percentile sample sizes, a regression ratchet, a second latency method, per-bit skew in CDC simulation, class-split latency histograms, X-blind testbench compares, per-crossing MTBF and our own per-level delays: [docs/verification_measurement_rules.md](verification_measurement_rules.md), records in [results/189_verification_rules](../results/189_verification_rules/README.md).
Design review mode (`python -m agent review <design-dir>`, read-only; findings with severity, place, evidence, rule, fix and confidence; improvement-request plans): [docs/review.md](review.md), with the pre-registered benchmark results in [results/84_review/README.md](../results/84_review/README.md).
Managed projects (brief 102, stage 1): a design may carry a `project.yaml` that marks each component `owned`, `frozen` or `excluded` and
lists the level it arrives at (RTL or an externally made netlist) and its interface contract. Ownership and the request's scope are enforced in the agent's tools,
not in a prompt; excluded parts are hidden from the agent and still built and signed off; an imported netlist is checked (interface, licence, simulation, `eqy`
against the supplier's RTL, boundary CDC and timing budgets) and given a trust label computed from evidence: [docs/managed_projects.md](managed_projects.md),
the demonstration [designs/b102_managed_fcs](../designs/b102_managed_fcs/README.md) and [results/102_managed](../results/102_managed/README.md).
Stage 2 adds a block that arrives already placed, routed and locked (`level: placed_routed`): a keep-out region its owners' constraints and the RapidWright tools must respect,
an import check of the lock and the footprint, and placement evidence (the block relocated by RapidWright and re-placed around, its internal interconnect delays compared, in picoseconds,
with Vivado as the referee): the demonstration [designs/b102_managed_pr](../designs/b102_managed_pr/README.md) and [results/102_managed_pr](../results/102_managed_pr/README.md).
Stage 3 integrates one real third-party RTL block (Alex Forencich's parallel CRC/LFSR from verilog-ethernet, MIT) as a frozen component vendored unmodified, with its licence, upstream commit and a hash per file checked against the source and a provenance report of what is theirs and what is ours: the demonstration [designs/b102_managed_ext](../designs/b102_managed_ext/README.md) and [results/102_stage3](../results/102_stage3/README.md).
Brief 102F closes the stage 1-3 gaps: the waiver files (`lint/`, `waivers.yaml`, in-source waivers) are the owner's, writes to frozen files are prevented while a tool runs design code (and mounted read-only in the container runner), the scope is in `config.json`/`summary.json` and re-checked by `resume`, and evidence signing is proposed: [docs/managed_projects.md](managed_projects.md) and [results/102f_managed_gaps](../results/102f_managed_gaps/README.md).
A portfolio pack (title, facts with their sources, stills and a short animation) is in [site/portfolio/](../site/portfolio/README.md).

## Start here: which command for which job

Most `python -m agent ...` commands need the access key ([Access key](access_and_private_parts.md#access-key)); the rows below marked "no key" do not.
Nothing on this table is checked by a model: `--help`, `--dry-run`, `models show` and `doctor` print text and call nothing.

| You want to | Command | Know first |
|---|---|---|
| to know what this machine is missing before a first run | `python -m agent doctor` (no key) | names each missing prerequisite with the command that fixes it (agent and graph extras, the access key, the private prompts path and its pin, the `fda-sim:2` image, Vivado, tool versions) and exits 1 while something the agent cannot run without is missing; never prints the key; the prompt manifest is compared with the pin only when a valid key is present ([agent/newcomer.py](../agent/newcomer.py)) |
| to see which models a run would spend on | `python -m agent models show` (no key) | prints the table and where each value came from; makes no call (`models check`, and `--probe`, need the key) |
| a command's options | `python -m agent <command> --help` (no key) | on an install without the agent extras the help is a short command table, with the install line |
| find a block in the IP library | `python -m agent ip search "<what you need, in words>"`, then `python -m agent ip show <entry>` (also `python3 -m flow.iplookup search ...`, no key) | matches by meaning, needs two matching words, and answers "nothing fits" with the near misses labelled as such; costs are measured on the Artix-7 only; SystemVerilog only, no FIFO (use AMD's XPM); `ip use` is the owner's command and adds a frozen component to an existing `project.yaml` ([docs/ip_lookup.md](ip_lookup.md)) |
| compare the measured variants of an IP block | `python3 -m flow.ipvariants --search <words>`, then `python3 -m flow.ipvariants <entry> --budget dsp=0` | plain Python, no Vivado; costs are measured on the Artix-7 only ([docs/ip_variants.md](ip_variants.md)) |
| a review of RTL you wrote | `python -m agent review <design-dir>` (`--no-judge`: the check suite alone) | read-only; no synthesis or simulation is run, so it reasons about the tests rather than running them ([docs/review.md](review.md)) |
| options to improve an existing design | `python -m agent improve <design> "<request>"`, `--analyse-only` first | reads existing reports only: with no `build/base` or `evidence` reports it has no timing or resource facts ([docs/strategy_options.md](strategy_options.md)) |
| a change to a design the agent made | `python -m agent resume <design-dir> "<change>" --dry-run` | the dry run prints the class, the entry stage and the words that matched. Classes and entry stages: area, latency, retarget 1; language, mapping 2; fmax, power 3; plus spec 0, arch 1, rtl 2, constraints 3, timing 6, board 9. A request that matches no class is a question, not stage 0 (`resume` exits 2 and asks); a documentation-only request is never guessed, so pass `--kind docs`. The earliest match wins, so "lower the latency but keep the interface" goes back to the spec (stage 0): split it or pass `--kind latency`. A bare "200 MHz" is a clock change (stage 3), but with a closure word ("close timing at 200 MHz") it is stage 6. `--kind` and `--from-stage` override ([agent/graph/pickup.py](../agent/graph/pickup.py), [results/149_goal_kinds](../results/149_goal_kinds/README.md)) |
| a goal with a number (LUTs, Fmax, power, latency) or a new part, on a design the agent made | `python -m agent revise <design-dir> --goal "lut<=700" [--retarget <part\|board>] --dry-run` | a goal is `<metric>[.<name>]<op><number><unit>`: the direction is fixed by the metric (`lut`, `ff`, `bram`, `dsp`, `power`, `latency` take `<=`; `fmax` takes `>=`), `=` is refused, and a bare number is an error where a unit is needed (`fmax` MHz or GHz, `power` W or mW, `latency` clk). A goal the committed, fresh measurement already meets re-runs nothing ("met by evidence": one build's number, not a promise for another seed; power is Vivado's estimate; fmax only if the build was timed at that clock). Otherwise area and latency enter at stage 1, fmax and power at 3; a retarget inside one device family at 3, to another family at 1 (planned in dry runs only, no live retarget run yet). The goals go into the run's copy of `spec.yaml` (`goals:`), never the source design; the closure loop, the latency loop (`--goal`) and the trace matrix read the same block ([agent/graph/goals.py](../agent/graph/goals.py), [agent/graph/revise.py](../agent/graph/revise.py), [results/159_typed_goals](../results/159_typed_goals/README.md)) |
| a VHDL design | `python -m agent run <spec.md> --hdl vhdl`, or `python -m flow.vhdl lint rtl --top <top>` | VHDL-2008 through GHDL; the test shell stays SystemVerilog ([docs/vhdl.md](vhdl.md)) |
| know which checks read a VHDL design | `python -m flow.sources <design-dir>` (`--help` lists the traps) | plain Python, read-only; a check that cannot read VHDL is PARTIAL or NOT RUN with "no reader for .vhd", never a clean pass; the CDC injection run fails closed on a VHDL crossing ([docs/vhdl.md](vhdl.md); measured in [results/153_vhdl_parity](../results/153_vhdl_parity/README.md)) |
| see whether the VHDL stage-2 fix changed the end-to-end agent | [results/167_vhdl_rerun](../results/167_vhdl_rerun/README.md) | 6 Haiku runs, none passed; 5 stopped at stage 1 on a VHDL `build.yaml` glob before the fix could act (inconclusive) |
| a Vivado build of a design directory | `flow/run_vivado.sh designs/<name> base` | local Vivado 2026.1 only; then `python -m flow inspect designs/<name>` opens the checkpoints ([flow/README.md](../flow/README.md)) |
| the project in a browser | `python -m navigator` | needs the access key; local only (127.0.0.1); prints a one-time address ([navigator/README.md](../navigator/README.md)) |
| everything else (`run`, `resume`, `document`, `review`, `models check`, `latency`, `improve`, including `improve --choose --dry-run`) | the same commands | exit status 2 with one line naming `FDA_ACCESS_KEY`; measured in [results/157_newcomer_cli](../results/157_newcomer_cli/README.md) |

## The flow

```
  spec.md (natural language)
     |
     v
  [1] clarify ......... spec.yaml: ports, pins, clocks, reset, latency, assumptions + reasons,
     |                  open questions; a human signs it off
     v
  [2] architecture .... block diagram, clocking plan, every clock-domain crossing
     |
     +-------------------------------+
     v                               v
  [3] golden model               [4] RTL + XDC
      model.py, from spec.yaml       SystemVerilog, pins from the board XDC,
      alone (never sees the RTL)     false paths for asynchronous inputs
     |                               |
     +---------------+---------------+
                     v
  [5] verify ........ cocotb + Icarus: RTL against the model, directed + random;
                     |  Verilator lint; deliberate mutants must fail the tests
                     v
  [6] implement ..... flow/run_vivado.sh: non-project Vivado Tcl in UltraFast stages (UG949): RTL DRCs,
                     |  synth + QoR assessment, place, route, closure reports, bitstream
                     |  (memory-guarded: one job, 1 thread, 6 GB cap; optional ILA from probes.yaml)
                     v
  [7] gates ......... flow/gates.py, stage by stage: RTL methodology; post-synthesis coverage, DRC,
                     |  methodology, QoR score (absent on the 2026.1 Basic tier); post-place hold; post-route slack, CDC, junction
                     |  temperature; bitstream present. Names the first stage that failed
                     v
  [8] bring-up ...... BRINGUP.md for a tester who did not design it, plus the test shell:
                     |  every design answers over the USB-UART, so a script can test the board
                     v
  [9] on the board .. flow/bringup.py: discover, program SRAM by cable serial, UART tests against
                        the model, ILA captures against the model, one JSON result       (F0B)
```

Steps 1-8 were done by hand for F0A. Since F2 the agent does steps 1-8 itself, and only the passes of the
**independent** checks (the hidden tests, the formal checks, the gates, the hardware) count; its own testbench never does.

## What F0A proves

| Piece | Where | Checked by |
|---|---|---|
| Memory-safe Vivado runner (refuses to start beside another Vivado or below 7 GB free; 6 GB cap; records time and peak memory) | [flow/run_vivado.sh](../flow/run_vivado.sh) | local builds, [results/f0a_2026_1](../results/f0a_2026_1) |
| Non-project Tcl flow with the reports the gates need | [flow/build.tcl](../flow/build.tcl) | local builds |
| Gates over the reports, one JSON per build | [flow/gates.py](../flow/gates.py) | CI: parser tests against real passing **and** deliberately failing Vivado reports |
| ILA insertion from a probe list, built both ways, cost recorded | [flow/debug.tcl](../flow/debug.tcl) | local builds |
| A reusable on-board test shell (UART register protocol, host driver, model) | [shell/](../shell/), [PROTOCOL.md](../shell/PROTOCOL.md) | CI: cocotb against the model, including 115200-baud bit timing |
| One T1 reference design, built by a general coding agent, from spec to bitstream | [designs/t1_dimmer_counter](../designs/t1_dimmer_counter) | CI: cocotb against the model + mutants; local: gates |
| Board files | [boards/nexys_a7_100t](../boards/nexys_a7_100t); the catalogue of 20 boards in [boards/catalogue.yaml](../boards/catalogue.yaml) | Digilent master XDCs (MIT, listed in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)) at a pinned commit; trust labels computed from evidence by [test_95_boards.py](../flow/tests/test_95_boards.py) |

The T1 build numbers on Vivado 2026.1 (timing, utilisation, ILA cost, run time and memory) are in
[results/f0a_2026_1/t1_dimmer_counter.md](../results/f0a_2026_1/t1_dimmer_counter.md); every one comes from the JSON next to it
([results/f0a_2026_1/README.md](../results/f0a_2026_1/README.md) lists the files).
Programming the board and testing on hardware is milestone F0B (below).

## Bring-up on hardware
```bash
python3 flow/bringup.py designs/t1_dimmer_counter
```

One command, no human in the loop: it checks the power gate (`power_ok`: on USB power, as in F0B, a bitstream is
programmed only if `report_power` says at most 0.5 W; see "Board onboarding" below for wall power), finds the one attached board by its JTAG cable serial and
its UART, programs the base build into SRAM (never flash), runs 8 UART tests that compare every response byte with
the shell and T1 models (identity and build stamp, 1,004 scratch loopbacks, error responses, timeouts, framing
errors, the T1 registers), programs the ILA build, arms the ILA by Tcl in step with UART writes, and checks four
captures cycle by cycle against the model (a COUNT write; the PWM at three dimmer levels). It writes
`results/<milestone>/t1_dimmer_counter_bringup.json`.

Measured on Vivado 2026.1 builds ([results/f0b_2026_1](../results/f0b_2026_1/README.md), wall power): the passing run's steps took
123.5 s: 8 of 8 UART tests, 4 of 4 ILA captures, LED on-time exactly as the model predicts at DUTY 0x08, 0x40 and 0xA0
(the ILA build uses one ILA IP with packed probe ports, the route the free Basic licence tier allows). An earlier run
failed at the ILA step on a probe-file fault the flow now repairs (`flow/ltx_fix.py`). The tests that need the board are marked `hw` and skipped in CI; CI re-checks
the committed captures instead.

Manual checks by the owner, made on the bitstreams of an earlier Vivado release and not repeated on 2026.1 (buttons count as specified, three visibly different dimmer levels):
[results/f0b/manual_checks.md](../results/f0b/manual_checks.md).

![T1 running on the Nexys A7-100T: display 40 (brightness) and 0000 (count), DONE and POWER LEDs lit](img/t1_on_nexys_a7.jpg)

## Board onboarding
Before an agent designs for a board it must know what is on it. For the Nexys A7-100T:

- [boards/nexys_a7_100t/inventory.yaml](../boards/nexys_a7_100t/inventory.yaml): every peripheral a design can reach
  (temperature sensor, accelerometer, PDM microphone, PWM audio, Ethernet PHY, USB HID host, USB-UART, QSPI flash,
  DDR2, microSD, XADC) with part, interface, pins, I/O standard, IDs, reset, pull-ups, clocking, a self-check,
  current and whether it is safe on USB power, and a source for every field (reference manual, schematic Rev D.0
  and D.3, data sheets). [tools/inventory_check.py](../tools/inventory_check.py) checks every pin against the master
  XDC in CI. Digilent's own demo projects are listed by name only, so later benchmarks can avoid them.
- [boards/nexys_a7_100t/power_budget.md](../boards/nexys_a7_100t/power_budget.md): regulators, shared rails, the
  FPGA's thermal limit in still air (thetaJA 18.2 C/W, so about 2.5 W reaches 85 C in a 40 C room). The power gate
  (`flow/hw.py` `power_ok`) now depends on how the board is powered (0.5 W on USB, 2.0 W on wall power, junction
  temperature and rail currents too), and `report_power` is run for the board's real thermal environment.
- Four read-only self-check designs, each with its pass rule pre-registered and a device model in simulation,
  proven on the board 3 times each with `flow/board_check.py` (board outcomes in [results/board_v2](../results/board_v2/README.md);
their bitstreams were built on an earlier Vivado release; all four rebuild on 2026.1 with every gate passing, not yet
programmed: [results/vivado_2026_1_remeasure/b2_builds.json](../results/vivado_2026_1_remeasure/b2_builds.json)):
  [b2_tmp_adt7420](../designs/b2_tmp_adt7420), [b2_acl_adxl362](../designs/b2_acl_adxl362),
  [b2_qspi_jedec](../designs/b2_qspi_jedec) (flash ID only: no write or erase opcode exists in its RTL, which a test
  checks) and [b2_mic_pdm](../designs/b2_mic_pdm).

## The UltraFast methodology as the backbone
The flow and the agent's stage machine follow AMD's UltraFast Design Methodology (UG949 v2026.1) stage by stage:
board and device planning, RTL, constraints, synthesis, implementation, timing closure, power closure, DRC
closure, configuration and debug. [docs/methodology.md](methodology.md) maps UG949's chapters to the plan's
flow steps, the reports `flow/build.tcl` writes and the gates `flow/gates.py` applies (with every threshold cited
to UG949), says where the flow deviates from UG949 and why, and defines the agent's stage machine for F2. The
per-stage procedures the agent reads (exact Tcl, thresholds, common failures) are nine skills in the private
knowledge bank. T1 built through the staged flow on Vivado 2026.1 passes every stage
([results/f0a_2026_1](../results/f0a_2026_1/t1_dimmer_counter.md)); the post-route QoR-assessment gate is absent on the free
Basic licence tier, not passed.
Clock-domain crossings follow one method for Vivado and Quartus (brief 207): each crossing has a latency bound, a skew bound and an
MTBF target, set as per-crossing bounds rather than as a clock uncertainty margin; `flow/cdc_margin.py` checks that they are present and
met ([docs/cdc_margin_method.md](cdc_margin_method.md), measured in [results/207_cdc_margin](../results/207_cdc_margin/README.md)).
Brief 219 fixed eight small defects from briefs 207, 208, 209a and the 209 pilot (heavy-slot deadlock, a Vivado crash in `report_clock_networks`, a Gray-bus false positive in `cdc_inject`, LOC site names, lint waivers, a record at the programming pause, mutation targets); the records are in [results/219_small_fixes](../results/219_small_fixes/README.md).

## Knowledge packs
The agent's know-how is a set of frozen, hashed knowledge layers in Agent Skills format: generic RTL skills, an AMD
vendor layer built from AMD's open Ross skills (as shipped, and distilled for this batch flow), an Artix-7 device
layer, a Nexys A7 board layer, and an offline searchable library. Since F1A2 the generic layer is a pinned tag of a
separate private generic RTL pack. They summarise AMD and Digilent documents, so they live in a
private repository; [knowledge/PACKS.md](../knowledge/PACKS.md) lists each layer's size and hash, which every scored
run will record. [docs/debug_playbook.md](debug_playbook.md) is the human companion to the gates.

Since brief 31 the bank also holds a device-family matrix (where AMD advice differs between 7-series, UltraScale+
and the two Zynq processing systems). The agent reads the target `part` from `build.yaml` and the bank loads only that
family's layer ([agent/tests/test_31_family_selection.py](../agent/tests/test_31_family_selection.py)); each area on the
expertise page lists its family differences from [site/data/family_diffs.json](../site/data/family_diffs.json).

Brief 36 adds skill routing behind a flag (`--skill-routing router`, off by default): a router node before each stage puts a
ranked shortlist of skill names and one-line descriptions into the role's prompt, and the roles load bodies on demand
(`load_skill(name=...)`, `skill_excerpt`, `skill_index`), over a hybrid BM25 plus embeddings index that also runs as a small
container. Measured on 12 labelled development tasks it did not beat today's section-filtered `load_skill` on recall, but it
cuts what a role reads from the knowledge tools ([docs/skill_routing.md](skill_routing.md),
[results/36_skill_routing](../results/36_skill_routing/retrieval.md)).

Brief 42 (harness engineering) adds three flags (`--harness-arm H1`, `H2` and `H9`). H1 is the default for development runs (owner decision,
2026-11-12, made after the data and not pre-registered); the baseline is `--harness-arm A0`, and H2 and H9 stay off unless
named. H1 manages the role agents' context: large tool results go to a file with a head-and-tail preview, and the
conversation is summarised from 40,000 tokens instead of 170,000. It acts only on the Deep Agents arm: it has no effect
on Claude Code runs, though their records are labelled H1. H2 protects against hangs: a static check refuses a cocotb
bench with an unbounded wait loop, `simulate` runs under a wall-clock watchdog derived from the bench's own simulation-time
budget, and a hang comes back as a structured result naming the test and the simulation time. H9 replaces large build, gates,
simulate and lint results with a deterministic typed digest (new tool `report_digest`). Measured on 4 tasks and 3 repeats with one
low-cost model: H1 used 33 % less cost (interval excludes 0), but its token and wall-time savings were not separated from the
baseline, and the pre-registered rule can be read either way, so the default is a decision rather than a pre-registered result;
scored benchmark and eval runs record their arm (`config.json`, `summary.json` key `harness_arm`) and frozen configurations pin A0; H9 saved 16 % of cost (below the 30 % bar); H2 did not separate from the
baseline; and two of the four tasks are never passed by any arm
([results/42_workflows/README.md](../results/42_workflows/README.md), [analysis](../results/42_workflows/analysis.md),
[runs](../results/42_workflows/runs.md), [pre-registration](../results/42_workflows/prereg.md)); the audit script is
[agent/tools/harness_audit.py](../agent/tools/harness_audit.py).

## The agent core
The flow's tools as a harness-neutral core: typed functions with JSON schemas, the same tools as an MCP server
(`python -m agent.mcp_server`), a security layer enforced in code (path jail, no free-form Tcl or shell, hardware
policy, redaction, audit log), and one trace format with replayed-trace CI. No language model is called.
[docs/agent_core.md](agent_core.md) has the tool list, the security rules with their tests, the known gaps
and the trace format; results of the real-tools smoke run are in [results/f2](../results/f2).

## The agent
A LangGraph + Deep Agents agent over the stage machine: gates decide every stage exit; the Clarifier, the Modeller, the Verifier
and the Designer are separate sub-agents whose inputs are enforced in code; a "grill me" spec interview
(human, or a spec oracle that answers only from a hidden full spec); a review page at every stage end with approve /
edit / rewind (files and Vivado checkpoints restored and hash-checked); agent-written benches run in a no-network
container. `python -m agent run|resume`; details in [docs/agent.md](agent.md).

### The Claude Code arm (05c, F2 part 3)

The same graph with each sub-agent turn run by headless `claude -p` on a Claude subscription, configured to
approximate a plain API call: our system prompt replaces the default, built-in tools off, only our MCP server, an empty
home and config. `python -m agent run ... --harness claude_code --cc-model claude-haiku-5-5`; details in
[docs/claude_code_arm.md](claude_code_arm.md). The same release has four agent fixes from the 05b diagnosis (spec
schema, model API contract, integer cycle-count timing parameters, superseded files).

## Closure loop and design-time plan

When a design passes simulation but misses timing, area or power, the closure loop edits the RTL, re-checks simulation
on an independent bench, rebuilds, and keeps a change only if it helped and broke nothing. It stops when every goal
holds or with a report of what it tried. Before the first build, a design-time plan maps each arithmetic chain to DSP
slices, block RAM or logic and picks the pipeline depth from a measured delay model.

On Vivado 2026.1, one run per case:
- the c13_hough_lines reference, which misses 100 MHz, closed in one iteration with and without the plan;
- seeded timing misses closed in 1 of 3 cases (c16_montgomery_mult at 200 MHz);
- the Designer working from the plan failed the hidden bench in all 6 attempts.

The second phase made it one joint loop. Every build's timing, power, DRC and methodology are diagnosed together, and
one planner picks fixes that do not conflict, preferring DSP slices, block RAM and shift registers. Each change is
checked after synthesis before any implementation run. A fix the spec or the architecture owns goes back to that
stage. Closure is claimed only after a sign-off: the bench again and every flow gate on the accepted files. Each
attempt is logged as data for choosing fixes. Seeded on the c13 reference, a block RAM budget of 1 and a power budget
of 0.145 W were both closed and signed off, in 3 and 4 iterations, one run each.

How it works, terms and commands: [docs/closure_loop.md](closure_loop.md). Results and caveats:
[results/62a_closure](../results/62a_closure/README.md), [results/62b_closure](../results/62b_closure/README.md). Both steps are off by default (`--design-plan`, `--closure on`).

## The benchmark
Benchmark v1 for scoring the agent: 24 natural-language tasks for the Nexys A7 (12 T1 blocks, 12 T2 peripherals),
each with a hidden full spec, an independent golden model, cocotb acceptance tests, deliberate mutants, a trap test
where a textbook or demo twin exists, an on-board check and a reference design built through every flow gate. A
third of each tier is held out by a seeded draw and lives in the private repository; a 40-spec training pool for
P1 and an 18-task contamination probe sit beside it. Frozen and hashed: [benchmark/README.md](../benchmark/README.md),
[benchmark/FROZEN.md](../benchmark/FROZEN.md), the owner's checklist [benchmark/OWNER_REVIEW.md](../benchmark/OWNER_REVIEW.md).

A separate course tier (07a1) ports the course projects of Parts 9-16 to the same layout, with its own split and freeze:
[benchmark/course/README.md](../benchmark/course/README.md), [benchmark/course/FROZEN.md](../benchmark/course/FROZEN.md).

Each course run is recorded in `results/course/<task>/run_N.json` with the escape-rate fields (internal pass, hidden
pass, outcome, escape level, tool runs, tokens, cost; 08a): [tools/run_record.py](../tools/run_record.py) derives and
back-fills them, [results/course/summarise.py](../results/course/summarise.py) prints per-task pass counts, pass@1/pass@k
and escapes by level.

## From one run to a design environment
[docs/design_environment.md](design_environment.md) proposes how the single-spec run becomes the inner loop of a
project of many modules: a `design.yaml` module graph with an interface contract per module, an interface-first spec
session, parallel module loops under the machine's Vivado limits, a top generated from the contracts, natural-language
changes that re-enter at the earliest stage whose inputs changed (worked out from input hashes, not by the model), and
ownership marks so that the engineer's own edits are never overwritten.

Stage P0 of the pilot is built ([docs/project_layer.md](project_layer.md)): the `design.yaml` and `contract.yaml`
schemas and checkers, stage keys from input hashes, `python -m project status` with a static dashboard, and a generator
that turns a contract into a cocotb contract test (proved on fixture RTL with ten deliberate violations). The worked
example is pilot 1, a 720p test pattern through a 3x3 median filter ([project/examples/video_median](../project/examples/video_median)),
described with hand-written evidence; nothing in it is measured yet.

Stage P1 adds phase 0, the spec session (`python -m project spec`, [docs/project_layer.md](project_layer.md#phase-0-the-spec-session-stage-p1)):
from the user's `system/spec.md` it writes the requirements, `design.yaml` and the contracts, all checked; the harness
asks one question per contract field the spec does not state, and every unanswered question is written down as an
assumption. Measured on two development-split specs with the spec oracle: [results/27b_p1](../results/27b_p1/results.md).

## Assurance and traceability

For every requirement of a design, which test or proof shows it is met, did that evidence pass, and what did it cover:
[docs/traceability.md](traceability.md). The output is DO-254-style evidence (DO-254 is the design-assurance
guidance for airborne hardware), a record of what was verified and how; it is not a claim of compliance with any
standard.

- **The matrix.** [flow/traceability.py](../flow/traceability.py) builds requirement to design element to test or proof to
  result to coverage, from `spec.yaml`, requirement tags in the source (above a cocotb test: `@req("REQ-03")` from
  [flow/req.py](../flow/req.py) or a `# req: REQ-03` comment; `// req:` on an assertion; `# req:` in a formal job) and the
  run records. Its gates name any requirement, test or coverage hole left without evidence (the gate table is in
  docs/traceability.md). [flow/trace_tag.py](../flow/trace_tag.py) migrates an existing design from its testplan.
- **Requirement quality.** The clarify stage rejects compound and vague requirements; T1's three compound ones were split.
- **Requirements strictness and the requirements report (brief 210).** `--requirements loose|standard|strict` sets what the spec interview may
  leave unanswered (each question has a risk class; a high-risk question must be answered or waived at standard, every question at strict; a waiver is a
  recorded decision), the handover lists the assumptions you did not confirm in every level, and every run writes `REQUIREMENTS_REPORT.md`: each requirement,
  where it came from, its evidence and pass, fail or pending. [agent/graph/requirements.py](../agent/graph/requirements.py),
  [flow/requirements_report.py](../flow/requirements_report.py), [docs/agent.md](agent.md#requirements-strictness-agentgraphrequirementspy-brief-210), results in
  [results/210_requirements](../results/210_requirements/README.md) (the re-scoring of recorded runs: [rescore.md](../results/210_requirements/rescore.md), tool
  [tools/requirements_rescore.py](../tools/requirements_rescore.py)).
- **The lab: instruments the agent can use (brief 221).** A lab file records the bench (instruments, channels, limits, which are onboarded, which a script may drive and
  which only the owner may touch); the interview asks only about gaps; stage 9 chooses, per requirement, a scripted instrument, a manual reading or the on-chip
  method and writes the steps into `BRINGUP.md`; every output a script could enable has a limit or is never enabled; the owner runs every instrument step and
  the agent only dry-runs them against mocks. [hil/lab.py](../hil/lab.py), [hil/lab_bringup.py](../hil/lab_bringup.py), [hil/lab_drivers.py](../hil/lab_drivers.py),
  [hil/lab.example.yaml](../hil/lab.example.yaml), [agent/graph/lab_interview.py](../agent/graph/lab_interview.py),
  [docs/agent.md](agent.md#the-lab-instruments-the-agent-can-use-hillabpy-brief-221), results in [results/221_lab_instruments](../results/221_lab_instruments/README.md).
- **Requirements readiness: build the requirements with the user until they are ready, then build (brief 227, `--readiness on`).** Stage 0 iterates: mechanical checks (the six properties of a good requirement, SHALL/SHOULD/WILL, a verification method per requirement, the interface contract, consistency, implementation-specific wording, derived defaults that the user has not validated), a requirements reviewer (a checklist from the knowledge bank), and two fresh readers who predict the behaviour for the same probe set from the requirements alone: a disagreement or a gap is a question, and the gate passes only when there is none. Then the set is frozen for that round of building, and the user validates it against the goals; a later change returns to stage 0 and is recorded, and each round's evidence sharpens the next round's requirements. At `--requirements strict` each timing, protocol, reset and functional requirement also has a structured layer written independently by a third reader, a generated property or a named check, and a show-back packet. With nobody to answer, or at the round or call limit, the run stops with `REQUIREMENTS_NEEDED.md` (exit status 3) and never guesses. [docs/requirements_readiness.md](requirements_readiness.md), [flow/readiness.py](../flow/readiness.py), [agent/graph/readiness.py](../agent/graph/readiness.py), results in [results/227_requirements_readiness](../results/227_requirements_readiness/README.md).
- **Run limits (brief 234).** The stop reason of a visit-limit stop names the open failed gate and its route; a route back gives the stages it passes again fresh visits; the run turn cap scales with the design's block count; the reply's thinking tokens are recorded: [docs/agent.md](agent.md), tests in [agent/tests/test_234_run_limits.py](../agent/tests/test_234_run_limits.py).
- **The Red Pitaya as a target and an instrument (brief 225).** The owner's STEMlab 125-14 is a board the agent can target ([boards/redpitaya_stemlab_125_14](../boards/redpitaya_stemlab_125_14/README.md); shell mode for
  instruments, bare mode for everything else; volatile loading by a script the owner runs), and the same box in the lab file with a mode (factory instrument or target loaded) so it is never planned to measure its own design.
  Also the lab tool `drive_instrument`, with `lab_limits` calling `check_drive`, and the Red Pitaya OS never-rule. [tools/rp_shell.py](../tools/rp_shell.py), [hil/redpitaya_load.py](../hil/redpitaya_load.py),
  [hil/redpitaya_regs.py](../hil/redpitaya_regs.py), [agent/core/lab_tools.py](../agent/core/lab_tools.py),
  [docs/agent.md](agent.md#the-red-pitaya-as-a-target-and-an-instrument-brief-225), [pilots/225](../pilots/225/make_specs.py), results in [results/225_redpitaya](../results/225_redpitaya/README.md).
- **Red Pitaya follow-ups (brief 235).** Why the vendor shell misses timing (not a version effect and not a dropped crossing: real same-clock logic in its deep-memory engines), our constraints overlay [boards/redpitaya_stemlab_125_14/shell/fda_overlay.xdc](../boards/redpitaya_stemlab_125_14/shell/fda_overlay.xdc) and what it does and does not claim, the new goal kind "block for a shell" (`python -m agent run ... --block-for-shell`; the constraints gate checks the block's ports against [shell.yaml](../boards/redpitaya_stemlab_125_14/shell/shell.yaml), not board pins; [agent/core/constraints.py](../agent/core/constraints.py) `FDA-BLK-1..6`), four agent runs of the two instruments on their final specs, the frequency meter's first-read failure root-caused, and the one-page owner pack for the board visit. [results/235_redpitaya](../results/235_redpitaya/README.md), [owner pack](../results/235_redpitaya/owner_pack.md), [tests](../agent/tests/test_235_block_for_shell.py), [hil tests](../hil/tests/test_235_redpitaya_followups.py).
- **Red Pitaya user slots did not answer the bus (brief 243).** Build `170300fd` read 0 in both user slots at the board visit: the vendor's clock domain crossing bridge reads a slot's answer two to three clocks after the block raises it, and a block that follows the one-cycle convention has dropped it (disproved: no ack, or no wen/ren; shown in simulation with the vendor's bridge and in the routed checkpoint). The fix is a bus adapter in front of every block, [boards/redpitaya_stemlab_125_14/shell/rp_bus_adapt.sv](../boards/redpitaya_stemlab_125_14/shell/rp_bus_adapt.sv), put there by `tools/rp_shell.py`; the loader script now sources the board's login environment, loads with a generated `load_fda.sh` and stops if a block's ID reads 0. The rebuilt image `d2f617ca` misses setup by 84 ps in the frequency counter's own span register (not met; stated, not hidden). [results/243_redpitaya](../results/243_redpitaya/README.md), [owner pack](../results/243_redpitaya/owner_pack.md), [tests](../hil/tests/test_243_redpitaya_bus.py), [bus-path simulation](../hil/rp_bus_sim/run_xsim.py).
- **Red Pitaya image meets timing (brief 244).** Build `d2f617ca`'s 84 ps miss was the frequency counter's `span` register (an end-of-gate update behind the edge counter, 16 logic levels); the repaired block publishes a gate's result one 125 MHz clock later, all registers together (documented, cross-checked, compared in lock-step with the old block over 19 gates). The rebuilt image `17e913f1` meets setup and hold (WNS +0.172 ns, 0 failing endpoints, `adc_clk` hold +0.011 ns), with no new exclusion or constraint; the bus-path simulation with the vendor's bridge passes on it; the owner scripts and pack for the next visit replace 243's. Nothing has run on the board yet. [results/244_redpitaya](../results/244_redpitaya/README.md), [owner pack](../results/244_redpitaya/owner_pack.md), [repaired block](../pilots/225/rp_freqcount/agent_244_rtl/README.md), [tests](../hil/tests/test_244_redpitaya_freqcount.py).
- **Change record.** [flow/change_record.py](../flow/change_record.py): input hashes, tool versions, knowledge-bank pin
  and flow commit (from the build manifest when present), and what changed since a baseline.
- **Check suite (brief 71).** One agent tool, `check`, over a registry of every design check (lint, standards, resets,
  CDC, methodology, DRC, exceptions, I/O, clocking, DSP/RAM mapping, control sets, FSM coverage, AMD IP notes, link plan,
  DOC gate, AXI4-Lite interface profiles), returning a short digest; the sign-off gates call the same registry: [docs/check_suite.md](check_suite.md),
  [flow/checks](../flow/checks), results in [results/71_check_suite](../results/71_check_suite/README.md).
  Brief 204a adds seven report-driven checks (logic levels, clock tree, fan-out, synthesis log, congestion, IP status, control-set bands): [docs/report_gates.md](report_gates.md), results in [results/204a_report_gates](../results/204a_report_gates/README.md).
- **Reset conventions (brief 70).** Measured costs of reset polarity and style on Artix-7 and UltraScale+, a survey of how AMD's own IP
  and generated block designs use resets, an audit of our RTL, and the `resets` check's cost notes: [results/70_resets](../results/70_resets/README.md).
- **HDL coding standard FDA-HDL v1.2.** [docs/hdl_coding_standard.md](hdl_coding_standard.md),
  [flow/hdl_rules.yaml](../flow/hdl_rules.yaml), checked by [flow/lint_ruleset.py](../flow/lint_ruleset.py) (Verilator lint,
  Vivado methodology, DRC and CDC, the design-standards checker), with waivers recorded.
- **Lean 4 (brief 124).** [docs/lean_assessment.md](lean_assessment.md): where a proof assistant would and would not help beside SymbiYosys, a dated survey of
  hardware proofs in ITPs and of LLM-plus-Lean work on RTL; the experiment is [formal/lean](../formal/lean/README.md)
  (the checksum equations of brief 119's TCP fast path proved for all inputs by a model, checked by Lean's kernel; records in [results/124_lean](../results/124_lean/README.md)).
- **Lean as a "proved for all widths" evidence tier (brief 125).** The `formal_lean` method of [the schema v1 matrix](traceability_v1.md#lean-proofs-formal_lean-brief-125)
  ([flow/lean_tier.py](../flow/lean_tier.py)): a theorem statement is the specification and a human approves it (`verif/lean_approvals.yaml`; until then the matrix says "statement not approved"
  and does not count the proof); since brief 135 the planner's acceptance on the owner's delegation is a second, separately shown and separately counted kind (`agent_delegated`, never a human approval), an approved statement that changes fails the gate, the axiom tier (kernel only, or with a compiled decision procedure) and the RTL link (a proof of a transcription,
  transcription tested, is shown as different from a proof about the RTL) are always printed, and the build status comes from `lake build` where Lean is installed and from a committed hash-pinned record
  (shown as "recorded build") in CI. Also a `proof` purpose in the [model table](model_config.md) and a [proof driver](../formal/lean/tools/prove.py); the gray-code lemma for every width
  ([formal/lean/Gray](../formal/lean/Gray/Spec.lean), proved by a model in two rounds, statements for the owner's approval; records in [results/125_lean](../results/125_lean/README.md)).
- **Tool-assessment notes** for Vivado 2026.1, Icarus, Verilator, SymbiYosys, cocotb and our gates:
  [docs/tool_assessment/](tool_assessment/README.md).
- **Specification to evidence, schema v1 (brief 116).** The human specifies the requirements (functional, performance, interface, safety), checks that
  the verification is thorough enough, and validates that the requirements and the checks serve what the design is for (verification: does the work meet its specification; validation: do the specification and the checks serve the goals), in short rounds of specify, build, verify, validate; the agent holds the knowledge to implement and verify; you can open any of it and do not have to.
  [flow/trace_v1.py](../flow/trace_v1.py) reads each `designs/*/verif/testplan.yaml` and the evidence files it names, computes pass, fail, not run, stale or
  bounded per item (never typed), rolls them up per requirement (a performance requirement is verified only by a measured value inside its bound), and
  writes a matrix per design and [a project roll-up](traceability_matrix.md). Hardware verification on the board, by instrument, is its own method, and a
  requirement that depends on an external element shows plainly whether hardware has closed it. The CI gate fails on an orphan check or an untraced requirement
  and reports staleness. Showcase: [designs/b96_kr260_10g/verif/matrix.md](../designs/b96_kr260_10g/verif/matrix.md); schema and rules:
  [docs/traceability_v1.md](traceability_v1.md); also on the site's Traceability page and the navigator's Traceability page.
- **Fresh evidence (brief 143d).** CI reads committed evidence records; it did not regenerate them. The nightly workflow
  [.github/workflows/fresh-evidence.yml](../.github/workflows/fresh-evidence.yml) re-runs the cheap evidence from the current tree and opens an issue when a committed record differs;
  [flow/fresh_evidence.py](../flow/fresh_evidence.py) does the runs and the comparison, [tools/fresh_evidence_local.sh](../tools/fresh_evidence_local.sh) the expensive set on the local PC
  (timer proposed in [tools/systemd/](../tools/systemd/), not enabled), and `python -m flow.trace_v1 show --fresh DIR` marks an item "committed record differs from fresh run";
  see [docs/traceability_v1.md](traceability_v1.md#fresh-evidence-brief-143d).
- **"Verified" as the product's defining property (brief 144, owner decision 26).** Every design, arithmetic function and IP-library entry ships a generated, hash-pinned
  verification record, `VERIFIED.md` and `verified.json`, with a computed label (`verified`, `verified except: ...`, `not verified: ...` or `not assessed`) that leads its README and its
  hand-over. The definition, and what "verified" never means: [docs/verified.md](verified.md); generator `python -m flow.verified`, checked in CI. Example:
  [designs/b119_tcp_fast/VERIFIED.md](../designs/b119_tcp_fast/VERIFIED.md); on the site's Verified page.
- **Results:** the matrices of T1 and two agent-built development designs, and three deliberately broken runs that
  each fail the right gate: [results/53_traceability](../results/53_traceability/README.md).

## Reproduce

Simulation, lint and the Python tests (what CI runs):

```bash
python3 -m venv .venv && .venv/bin/pip install pyyaml pyserial pytest cocotb==2.0.1   # plus iverilog (apt)
.venv/bin/python -m pytest -q                                   # models, gates parser, host driver, cocotb
designs/t1_dimmer_counter/tests/run_mutants.sh                  # every deliberate bug must be caught
flow/lint.sh                                                    # needs Verilator
```

Running the agent itself needs more than the tests do: the `agent` and `graph` extras of [pyproject.toml](../pyproject.toml) (`.venv/bin/pip install mcp==2.3.0 jsonschema langgraph==1.2.19
langgraph-checkpoint-sqlite==3.1.3 deepagents==0.7.32 langchain-openai==1.7.3`), an
access key in `.env` ([Access key](access_and_private_parts.md#access-key)), the bench sandbox image (`docker build -t fda-sim:2 agent/container`; agent-written
benches run in it without network), the private prompts and knowledge packs (owner access only, see [Private prompts](access_and_private_parts.md#private-prompts-brief-99)),
and model access: in the built-in model table a plain `run` (the default `--harness deepagents`) uses OpenRouter only, while
`review`, `improve`, `--spec-tests`, Lean proofs and the document cross-read use a signed-in Claude Code CLI.
`python -m agent models show` prints which endpoint and model each purpose will use before anything is spent.

The bitstream (local only: **Vivado 2026.1** at `/opt/Xilinx/2026.1`, at least 7 GB of available memory (the runner checks), Linux
with `systemd-run --user`):

```bash
flow/run_vivado.sh designs/t1_dimmer_counter both     # base, then the ILA build; gates run after each
python3 flow/summarise.py designs/t1_dimmer_counter --out results/<new folder>   # never over a committed record
```

Vivado does not run in GitHub Actions (the install is about 100 GB); its results are committed under `results/`.

Faster Vivado (brief 33): the runner reuses an earlier build of the same inputs (a cache hit runs no Vivado; an earlier
stage reached resumes from its checkpoint), takes its thread count from `FDA_VIVADO_THREADS`, and can hash a build's
placement and routing. Measured on Vivado 2026.1 in [results/33_vivado_speed_2026_1](../results/33_vivado_speed_2026_1/results.md).
For batches too big for the build PC, [cloud/](../cloud/README.md) has a design and scripts for an AWS EC2 burst runner
(owner-run; not yet run against AWS).

## Layout

```
flow/        runner, Tcl flow, ILA insertion, gates, summaries, lint, cocotb helper; board discovery,
             programming, ILA capture and bringup.py (F0B); board_check.py (04c)
flow/ipgen/  external design tools driving AMD IP configuration (brief 19): the xsim file-I/O harness, FIR and CIC adapters
             (scipy design -> .coe/CONFIG.* -> create_ip read-back -> bit-exact xsim check -> OOC synthesis), the signal-chain
             model and diagram; worked examples in results/19_ipgen_2026_1/
partition/   the synthetic large system, the Vivado sweep (queued) and the vendor-slice comparison scripts for the partitioning study (brief 151;
             [partition/README.md](partition/README.md), [docs/partitioning_study.md](docs/partitioning_study.md), [results/b151](results/b151/README.md));
             library blocks [pipe_reg](ip_lib/pipe_reg/README.md), [credit_chan](ip_lib/credit_chan/README.md) and [axi_reg_slice](ip_lib/axi_reg_slice/README.md)
flow/net/    packet-processing evidence (brief 40): scapy traffic, Python golden models, the bench runner (Icarus; xsim
             optional), seeded-fault runner, line-rate measurement, ip.yaml checker and README generator
arith/       the arithmetic library (brief 139b; [arith/README.md](arith/README.md)): divider, rounding, square root, leading-zero count, each with spec, model, variants, proofs and a rerunnable harness
ip_lib/      the project's own IP library ([ip_lib/README.md](ip_lib/README.md)); first entries: the brief-40 networking
             blocks (RMII MAC, parser, exact/LPM/ternary tables, rewrite, queues and schedulers, L2 switch); entries can hold
             several implementations, each with a measured cost ([docs/ip_variants.md](docs/ip_variants.md),
             flow/ipvariants.py, flow/ipchar.py; find an entry by plain words with `python -m agent ip search`, [docs/ip_lookup.md](docs/ip_lookup.md), flow/iplookup.py) and a FIR entry with four variants; the
             tri-mode RGMII MAC ([ip_lib/eth_mac_rgmii](ip_lib/eth_mac_rgmii/README.md)) with its 0.2 filter, VLAN,
             pause, statistics and jumbo frames, and the network blocks (MDIO, ARP, ICMP echo, IPv4/UDP
             receive and transmit, IGMPv2), run together in [designs/b63d_nexys_net](designs/b63d_nexys_net/README.md)
arith/       the arithmetic library (brief 139a, [arith/README.md](arith/README.md)): integer adders/subtractors, multipliers and
             multiply-accumulate, each with a specification, a bit-exact model, 3 RTL variants, simulation against the model with seeded faults,
             SymbiYosys equivalence, Lean statements, a traced testplan and prepared (not run) out-of-context Vivado builds for Artix-7 and K26
             and (brief 139d) the elementary functions exp2, log2, sincos and atan2/magnitude: table-plus-polynomial and CORDIC variants with measured error bounds
             (briefs 139a, 139e, 148 and 161 add adders, multipliers, floating point and the frequency-domain suite: an FFT with AXI4-Stream wrappers and helpers, block floating point, a 2-parallel FFT and AXI fast convolution: [docs/fft_suite_plan.md](docs/fft_suite_plan.md))
flow/softcpu/  the supplied soft processor and its program (brief 337B1, [docs/softcpu.md](docs/softcpu.md)): a MicroBlaze V
             component chosen by build.yaml `soc:`, its interface sheet and C header, and `firmware:` compiled into the bitstream
flow/blockdesign/  block designs (brief 65A, [docs/blockdesign.md](docs/blockdesign.md)): the YAML format and its schema, the
             validator, connection/clock/reset automation, the address editor (C header), the generator, the viewer and the
             check of the viewer's graph against the synthesised hierarchy; worked example designs/b65a_axil_soc
debug_core/  debug on the board from a plain-English request (brief 50A, [docs/debug.md](docs/debug.md)): the request parser,
             the RTL-name resolver, the plan, debug builds per probe set, the instrument drivers (vendor ILA, mock),
             the common capture format with VCD, the answer and queries, the static viewer; demo_t1.py (the board demo)
flow/handover.py, flow/doccheck.py  documentation (brief 68): handover.yaml to README.md and AGENT.md, and the checker;
             agent/graph/document.py (the agent's DOC step and gate) and agent/graph/pickup.py (resume from a handover)
shell/       the test shell: RTL, protocol, host driver, model, tests
boards/      board files (Nexys A7-100T: board.yaml, master XDC, inventory.yaml, power_budget.md; KR260: board.yaml, kr260-pins.xdc; the catalogue's other boards)
             and the board catalogue (brief 95: catalogue.yaml, SCHEMA.md, 18 more board directories with their smoke designs)
tools/       inventory_check.py (board inventory against the master XDC); git_guard.py (the tests must not move the checkout they run from; checked at the end of every pytest session by conftest.py)
agent/       core/ (tools, security, trace, replay, smoke) and mcp_server/ (05a); tests/ with the replay fixture
project/     the project layer (brief 27 P0): design.yaml and contract.yaml checkers, stage keys, status and dashboard,
             the contract-test generator; examples/video_median (pilot 1, described); tests/ with fixture RTL;
             phase0.py (brief 27 P1: the spec session) and phase0_format/ (the drafter's format example)
designs/     one directory per design: spec.md, spec.yaml, model.py, rtl/, design.xdc, probes.yaml,
             build.yaml, tests/, BRINGUP.md
benchmark/   benchmark v1: tasks (development split), training pool, bench library and tools, manifest, owner review;
             benchmark/course/: the course-tier tasks (Parts 9-16), splits, manifest
showcase/    showcase projects that are not yet designs (brief 78: codec_audio, the spec, model, register file and measurement scripts; brief 79: pdm_decimator, the PDM microphone to 48 kHz audio path: spec, model, measurement scripts)
results/     committed build and bring-up results, per milestone
cloud/       the AWS EC2 burst runner for Vivado batches (brief 33): fda_cloud.py (start, status, sync, run-batch,
             fetch-results, stop; budget, auto-stop), instance/ scripts, BUILD_AMI.md; tests against mocked EC2
axi_tx/      the on-chip AXI transactor: rtl/ (sequencer, AXI4-Lite master, stream source and sink, rule monitors,
             counters, scoreboard, demo targets), host/ (program format, model, host, board runner), programs/, tests/,
             formal/ (rule proofs and checker mutants), vivado/ (AMD IP probe, resource table); board design designs/b59a_axi_tx
amd_ip_probe/ black-box probes of AMD's AXI4-Lite IP in simulation (brief 69): run_probe.py, tb/ (one bench per IP and the shared
             transactor/checker harness), summary_spec.py and summarise.py (the summary table), tests/; results in
             results/69_amd_ip_conventions; the agent's note is flow/amd_ip_notes.py
hwsw/        the HW/SW interface (brief 64A, [docs/hwsw.md](docs/hwsw.md)): regmap.py (one YAML -> AXI4-Lite register block,
             C header, Python driver, markdown, and the check that they agree), partition.py (the cost model: software,
             custom instruction, accelerator; break-even, Amdahl, decision), cfu.py (an ip_lib entry with a function-unit
             contract -> a CPU custom-instruction unit, EX-stall or MEM-completion style), cfu_core/ (a pinned copy of
             the BRV32P RV32 core, the patches that wire a unit in, the benchmark), regmap_ooc.py, examples/, tests/
hil/         hardware-in-the-loop ([hil/README.md](hil/README.md)): cdc_soak/ (the CDC soak rig, brief 11b: RTL, simulation, Vivado builds, run plan);
             instruments/ (drivers: board lock, shell instruments, audio, sysmon, M2K, Pluto analyser, Red Pitaya, decode, models), ip tests
site/        the showcase site (static, Vercel): export.py (results -> data), build.py (pages, number check),
             leak_guard.py, src/, data/, public/, tests/; the preview link is in the pull request;
             problem catalogue: catalogue.yaml + catalogue_parts/ (domains, descriptions), catalogue_pages.py,
             traces/ (one adapter per task that runs its hidden/model.py for the page animation)
             agent page ("The agent"): agent_arch.py (the LangGraph and role agents read from agent/graph -> data/agent_graph.json),
             agent_page.py (its SVG figures); a site test fails if the drawn graph differs from the compiled one;
             its harness section reads the role agent's middleware, tools and limits from the code (agent_arch.harness)
             home page's feedback loop (brief 47): [loop.py](site/loop.py) (stations, labels from run records, the replayed
             tour -> data/loop.json), [loop_page.py](site/loop_page.py) (the SVG), [data/loop_legs.yaml](site/data/loop_legs.yaml)
             (each leg of the loop: automated, being built, or needs a person, with evidence; "legs automated: N of M")
             "Why this agent" page (brief 193): [why.py](site/why.py) reads [why/why.yaml](site/why/why.yaml) (prose with {name} placeholders,
             each value read from a committed file; the build fails on a typed number) -> data/why.json; [why_page.py](site/why_page.py) draws it
             story pages (brief 117): the home page leads with who specifies, who implements and who judges, a flow figure with
             hardware verification as its own layer, and an evidence matrix; [worked.py](site/worked.py) reads
             [worked/worked.yaml](site/worked/worked.yaml) and the committed records (each fact is a JSON locator or a quote that
             must occur in the record) -> data/kr260.json; pages "Worked example" (the KR260 10G path) and "Inspect it"
knowledge/   PACKS.md: names, sizes and hashes of the private knowledge packs (no pack content)
docs/        methodology.md (UG949 -> flow stages, gates, deviations, the agent's stage machine);
             verification.md (V-stages, proof methods, the simulator-portable stack, gates, mutation);
             design_standards.md (v1.1: the rule table and how each rule is checked);
             traceability.md (the requirements matrix, tags, gates, change record); hdl_coding_standard.md (FDA-HDL v1.2); check_suite.md (the check tool and its registry); oss_synth_eqy.md (Yosys + ABC into Vivado, and the eqy equivalence gate); eye scan: [flow/eyescan/README.md](flow/eyescan/README.md);
             tool_assessment/ (one page per tool: used for, independent checks, limits);
             agent_core.md (tools, MCP server, security rules, traces); agent.md (the 05b agent graph; benchmark tasks as agent runs, 07a2-prep); claude_code_arm.md (the 05c Claude Code arm); role_models.md (the 05f per-role model routing; brief 214: cost routing by stage, escalation and k-way attempts, off by default); doc_crossread.md (brief 114: the blind document cross-read); coverage_sva.md (brief 218: the coverage-directed stimulus loop and assertions written from requirements, both opt-in); requirements_readiness.md (brief 227: stage 0 until the requirements are ready, the readiness gate, the reviewer and the readers); reproducible_examples.md (brief 195: examples a user can re-run, with reference runs and what should match against what varies); model_config.md (brief 108: one table of endpoint, model and options for every model call, `python -m agent models show`); deterministic_mode.md (brief 107: the model-call tape, `--deterministic`, levels 1 to 3); test_writer.md (the 05g Verifier diagnosis, turn trace, formal re-plan, QoR gate);
             project_mode_parity.md (what project mode and the wizards give that non-project mode does not, measured; cross-probing);
             ipgen.md (the ipgen pipeline, the adapter interface, candidate IPs); ipgen_tradeoffs.md (design only: the drop-down trade-off view);
             design_package.md (brief 174: the package folder, ingest of board files into sourced facts, an existing design to change in part, the frozen-file gates);
             design_environment.md (design only, brief 27: projects of many modules, contracts, re-entry by input hash, the engineer's own edits);
             fsm.md (brief 24: the reference controller, the FSM coverage check, the drills);
             vhdl.md (VHDL-2008 designs: how to ask for one, the language boundary with the SystemVerilog shell, what runs where);
             project_layer.md (brief 27 P0 and P1: the design.yaml and contract.yaml formats, status, the contract test, phase 0);
             hwsw.md (brief 64A: the register-map single source, the partitioning cost model, IP library entries as custom instructions);
             debug_playbook.md (for humans: what each gate rule ID means); debug.md (brief 50A: plain-English debug requests on the board); img/ photos (metadata stripped);
             eval/eval1_preregistration.md (the eval-1 held-out evaluation, fixed before any scored run)
```
