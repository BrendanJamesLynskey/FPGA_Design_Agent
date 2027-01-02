# flow/: the Vivado flow and its gates

Everything here runs **locally**: Vivado (2026.1; `version_pin.py` picks the install) cannot run in GitHub Actions. CI covers simulation, lint and the
Python code only.

| File | What it does |
|---|---|
| `run_vivado.sh` | The memory-safe runner. `flow/run_vivado.sh designs/<name> [base\|ila\|both]` |
| `declared_first.py` | **Brief 530.** Before Vivado runs, `xvlog` reads the design's sources: a name used above its declaration stops the build with the file, the line and the mend, since Vivado's simulator refuses it ([docs/declared_first.md](../docs/declared_first.md)) |
| `prepare.py` | `build.yaml` (+ `probes.yaml`) to `inputs.tcl` / `probes.tcl`; computes the build stamp |
| `build.tcl` | Non-project flow in UltraFast stages ([docs/methodology.md](../docs/methodology.md)): read, `synth_design -rtl` + RTL methodology DRCs, `synth_design` + post-synthesis reports (incl. `report_qor_assessment`), (ILA), `opt_design`, `place_design`, `phys_opt_design` + post-placement timing, `route_design`, closure reports, `write_bitstream` **Brief 140:** right after `synth_design`, a design that holds AMD debug IP (an ILA IP, a Debug Bridge) gets `implement_debug_core` (its debug hub, which `opt_design` would make a step later) and the ILA's trace-RAM `CLOCK_DOMAINS` set to `COMMON` as `opt_design` does (Opt 31-422); `no_clock_unloaded_synth.txt` lists output pins in check_timing's no_clock list that drive nothing. No debug core, no change. [results/b140](../results/b140/README.md) |
| `softcpu/` | **Brief 337B1.** The supplied soft processor (`build.yaml soc:`) and its program (`firmware:`): parameter checks, block design, C header and interface sheet from one set of values, cached out-of-context synthesis, compile and image checks, `updatemem` in `build.tcl` and the gate `bitstream_holds_firmware` ([docs/softcpu.md](../docs/softcpu.md)) |
| `version_pin.py` | **Brief 21.** The Vivado version the knowledge bank was measured on (`KB_MEASURED_VERSION`) and the record `gates.py` writes into `gates.json` (`vivado_version`, `kb_measured_version`, `kb_version_match`); a console note when they differ. Never a gate. |
| `xpm_cdc.tcl` | The timing exceptions of AMD's `xpm_cdc_*` macros, applied by cell name right after `synth_design` (the non-project flow does not apply their scoped constraints; QR1 measured -1.364 ns on a correct crossing without it); sourced by `build.tcl` **Brief 140:** a kind AMD's own scoped XPM exceptions already cover (Vivado applies them in a build with the Debug Bridge, ILA and PS8: "Project 1-1714") is left to AMD, so the two copies no longer override each other; any other kind and any design where AMD's files are not applied get these rules as before. **Brief 355:** a first stage fed only by ports the flow has already false-pathed (`known_post.xdc`) gets no second false path, which Vivado would report as overridden |
| `cdc_paths.tcl`, `cdc_structure.py` | **Brief 16.** Every register-to-register path whose launch and capture clocks are asynchronous, from the synthesised netlist (`cdc_paths_synth.rpt`), classified with the `report_cdc -details` rows of every severity: ASYNC_REG chain, XPM macro, Gray/handshake/FIFO with its exception, reset bridge, or unsafe (rules U1-U7). Gate `post_synth_cdc_structure_clean`; waivers in `architecture.yaml` `cdc_waivers` with a reason. **Brief 140:** the exception of an XPM handshake or Gray instance is also read from the timing exceptions (`XEXC` lines of `cdc_paths_synth.rpt`) when AMD's CDC-15 waiver leaves report_cdc no row for it; a crossing with both ends inside AMD's debug hub or ILA core is class `debug ip` (listed, not a failure), a crossing from our logic into one is still checked. **Brief 531:** a FIFO store made of registers is judged as a whole (`STORE` lines): every word bounded, and a synchronised Gray pointer made from its own write address (`WRITE`, `LAUNCH` lines), wide enough to choose the word |
| `edge_checks.py` | **Brief 500.** Two checks on the elaborated RTL (Yosys and slang): every asynchronous input ends in one synchroniser, and the two sides of a crossing that keep one state are reset together. Written to `edge_checks.json` before Vivado runs, read by `gates.py`; what it cannot judge is a warning, not a gate ([docs/verification.md](../docs/verification.md)). |
| `cdc_inject.py`, `cdc_inject_run.py`, `cdc_models/` | **Brief 16.** Synchroniser-delay injection (cycle-level; run under Icarus, written to also suit Verilator): every first-stage `ASYNC_REG` register and every XPM macro stand-in gets a random extra 0 or 1 destination cycle (`FDA_CDC_INJECT_SEED`, wired into `cocotb_run.py`); `cdc_inject_run.py` runs a design's own tests plain and with N seeds and writes `build/verif/cdc_inject.json` for `verif_gates.py --cdc-inject` (checks `cdc_structure_clean`, `cdc_injection_clean`). The harness runs it in `v3_evidence` (not a registered tool: a new tool would change the model's tool list, which the eval-1 golden request test freezes) |
| `pin_checks.py`, `pin_delays.tcl` | **Brief 515.** Two checks at the pins that meet another chip, on the elaborated RTL (`pin_checks.json`) and, after routing, with the FPGA's own pin delays (`pin_delays_route.tsv`): a serial input is sampled after the device can have sent the bit, and serial clocks, selects and open-drain lines are driven cleanly. The data-sheet numbers come from `io_interfaces`, kind `sampled_read`; what is missing is asked for by name ([docs/verification.md](../docs/verification.md)). |
| `clock_mux_check.py`, `clock_mux_dump.tcl` | **Briefs 208 and 514.** Clock multiplexers: the dump (`clock_mux_<stage>.tsv`, written after synthesis and after routing) and the one verdict function (`judge`) behind the gates `post_synth_clock_mux_clean` and `clock_mux_clean` and the check suite's `clock_mux`. What it cannot judge is a warning, not a gate ([docs/verification.md](../docs/verification.md)). |
| `exceptions_check.py`, `mcp_paths.tcl` | **Brief 20.** The exception gate (`post_synth_exceptions_clean`, `exceptions_clean` after routing): `report_exceptions -ignored` empty, every exception covers an endpoint (`-coverage`), no CRITICAL WARNING or ERROR from an XDC line in `vivado.log` (a typo drops the exception), no TIMING-24/-29/-47 or XDCH-1, and every multicycle path's registers share a real clock enable (`mcp_paths_<stage>.txt`; Vivado 2026.1 raised no TIMING-46 for tied CE, after synthesis or placement). Failures name the XDC file and line. Fixtures and measured table: `tests/fixtures/timing_exceptions`, `results/20_timing_exceptions_2026_1` **Brief 45:** ignored exceptions that come from AMD's debug cores (the ILA's own scoped constraints: Position after the last timing command of our XDC, and every cell pattern inside `ila_core_inst`/`dbg_hub`/...) are `EXC-IGNORED-DEBUG-IP`, listed under `info`, not failures; the same rows from our XDC still fail. Fixture: `tests/fixtures/ila_exceptions/`. **Brief 140:** an ignored row that is exactly one of AMD's scoped XPM templates (no path, or covered by another effective exception) is `EXC-IGNORED-XPM-SCOPED`, listed under `info`. |
| `io_check.py`, `io_paths.tcl` | **Brief 20 part B.** The I/O gate (`post_synth_io_constraints_clean`, `io_timing_clean` after routing): no non-zero delay on a slow or asynchronous port (`boards/<board>/board.yaml` `slow_ports`), every non-zero delay with a data-sheet formula in a comment, no `-min` above `-max`; for the interfaces a design declares (`io_interfaces` in spec.yaml or build.yaml: kind, ports, clock, data sheet) both `-max` and `-min` per edge, the values the data sheet gives, the right reference clock and period, IOB packing, a synchroniser where the device has its own clock, and setup and hold slack reported separately. After routing `gates.json` also records the worst paths' uncertainty breakdown and corner, and the implementation-only margin (`timing_margin_ns` in build.yaml: applied for opt/place/phys_opt, removed before routing, UG949 ch. 6). A forwarded-clock port no longer counts as an output without a delay. Fixtures and measured tables: `tests/fixtures/io_timing`, `results/20_timing_exceptions_2026_1/io_table.md`, `uncertainty.md` |
| `seal.py`, `seal_exec.py` | **Brief 395.** Every program a run starts on this machine runs under a Landlock allow-list (`FDA_SEAL_HOST_TOOLS=0` turns it off); what it does and does not cover: [docs/effects.md](../docs/effects.md). |
| `security.py`, `security.tcl` | **Brief 196.** `production_secure`: the request (from the run's pin `FDA_SECURITY`, else build.yaml `security`), the Vivado settings it becomes (set before `write_bitstream`, read back after it), the debug inventory and the system-monitor dump of the implemented design, and the gates `security_encrypt`, `security_authenticate`, `security_readback_off`, `security_strip_debug`, `security_sysmon_shutdown`, `security_profile_met` and `security_policy_pin`. No code here makes, reads or programs a key, eFUSE or BBRAM. `python -m flow.security sysmon-init <board>` writes the SYSMONE4 INIT values of a board's operating limits. Datasheet: [docs/security.md](../docs/security.md). |
| `iob_check.py`, `iob_paths.tcl` | **Brief 129.** The I/O-block packing check (gate `iob_packed`, rule HDL-IO-01): every register marked `IOB TRUE`, or in an interface declared `iob: true`, must sit in the I/O block after routing; if not, the finding names the cell and Vivado's reason (its Place 30-722, Place 30-73, Constraints 18-5572 and 18-639 messages, else what the netlist shows). Unmarked registers beside a synchronous interface's pin are advice. Measured in [results/129_iob_packing](../results/129_iob_packing/README.md). |
| `offchip_model.py`, `offchip_check.py`, `offchip_data/driver_models.json` | **Brief 155.** What an off-chip output does to a line and a receiver: AMD's IBIS output models (pull-up and pull-down V-I curves per corner, die capacitance, 20-80 % edge time; derived by `tools/ibis_extract.py`, the IBIS files are not committed), a lossless line (method of characteristics, checked against the lattice diagram) and a lumped load, giving overshoot, ringing, settling and the first-incident level at the receiver. `offchip_check.py` reads the spec's `off_chip:` groups and the XDC and raises the advisory `OFFCHIP-*` findings (overshoot beyond VCCO + 0.2 V, a first incident wave that misses VIH/VIL, ringback through the threshold, DRIVE far from the match, VCCO and DRIVE legality, differential termination) and proposes IOSTANDARD, DRIVE, SLEW and series resistor, as two answers per port group (brief 164: the best DRIVE and SLEW for the board as built, and the optimal setup if the resistor can change; the device comes from the spec's own `family:`, `part:` and `bank_type:` keys). Not a gate yet. [docs/offchip_io.md](../docs/offchip_io.md), [results/155_offchip](../results/155_offchip/README.md) |
| `inspect_build.py`, `inspect_views.py`, `__main__.py` | **Brief 118.** `python -m flow inspect designs/<name>`: opens a finished build's checkpoints (a Vivado project plus `open_<stage>.tcl`), records the stamp and commit and warns on a changed tree, writes `INSPECT.md` and static browser views. `FDA_INSPECT_CKPTS=1` makes `build.tcl` also write `post_opt.dcp` and `post_place.dcp` ([results/118_inspect](../results/118_inspect/README.md)) |
| `xprobe.tcl`, `xprobe_run.tcl`, `xprobe.py` | **Brief 18.** Cross-probing as data: RTL file and line, module, site, clock region and routed tiles of the worst setup and hold paths and the high-fanout nets, as `build/<variant>/xprobe.json`, plus an SVG device map. `FDA_XPROBE=1` makes `build.tcl` write it after the routed reports; `gates.py` adds the summary to `gates.json` as evidence (no gate reads it) |
| `mmcm_search.py`, `clkwiz_probe.tcl`, `mmcm_timing_probe.tcl`, `cmt_check.tcl`, `cmt_check_probe.tcl`, `wizard_probe.tcl`, `wizard_probe2.tcl`, `mig_impl_check.tcl` | **Brief 18.** Measurement scripts for the wizard comparison ([docs/project_mode_parity.md](../docs/project_mode_parity.md)): the Clocking Wizard in batch against the KB's M/D/O search, timing jitter on a hand-instantiated MMCM, the other wizards' `CONFIG.*` readback, the MIG example design through placement. Not part of a normal build |
| `ipgen/` | **Brief 19.** External Python design tools driving AMD IP configuration: `harness.py` + `tb/tb_axis_io.sv.tmpl` (the xsim file-I/O harness: stimulus and a seeded valid/ready schedule from files, every output beat to a file, word-for-word comparison in Python), `run.py` (the common runner: create_ip + read-back, xsim, out-of-context synthesis), `fir_design.py`/`fir_adapter.py` (FIR Compiler 7.2), `cic_design.py`/`cic_adapter.py` (CIC Compiler 4.0), `chain.py`/`chain_svg.py` (signal-chain predicted and measured numbers, block diagram). Heavy-slot rules apply to the Vivado stages. [docs/ipgen.md](../docs/ipgen.md) |
| `debug.tcl` | Post-synthesis ILA insertion from `probes.yaml`: by default one ILA IP added to the netlist, the probes packed into at most 5 ports (`insert_ila_ip`: what the free Basic tier of 2026.1 allows); `FDA_ILA_INSERT=core` keeps the `create_debug_core` / `connect_debug_port` route for a tier that allows it; writes `probe_map.txt` and, at the end, the `.ltx` |
| `gates.py` | Parses the reports into one JSON and passes or fails the build, stage by stage (`rtl`, `post_synth`, `post_place`, `post_route`, `bitstream`), naming the first stage that failed **Brief 140:** `post_place_hold` takes the worst hold slack outside AMD debug-IP clocks (clocks named for the Debug Bridge's TCK divider, soft BSCAN TAP or the hub; tables of `timing_summary_place.rpt`), whose pre-route clock skew is judged by `post_route_hold` instead; the split is recorded in `post_place.hold_debug_ip`; a table that does not match the design summary leaves the design-wide value in force. The post-synthesis no_clock count leaves out output pins with no load |
| `summarise.py` | Collects `gates.json` + `run.json` of the variants into `results/<milestone>/` |
| `cocotb_run.py` | Runs a cocotb module under Icarus from pytest (used by every RTL test) |
| `bench_pins.py` | **Brief 503.** Before `cocotb_run.py` builds anything: a bench that writes straight to a two-way (`inout`) pin of the simulated top fails, with the line and the remedy (a wrapper with resolved nets as the top). What it cannot decide is warned as "not judged"; a signal write inside a broad `except` is warned. It reads the bench by its syntax tree, so it does not see a write through a hierarchical path below a wrapper, from SystemVerilog or a simulator script, or through `exec` |
| `lint.sh` | Verilator `--lint-only -Wall` on the shell and every design's top |
| `traceability.py` | Builds the traceability matrix (requirement, design element, test or proof, result, coverage) and its five gates, each naming the ids it misses. [docs/traceability.md](../docs/traceability.md) |
| `req.py` | The `@req("REQ-01")` decorator for cocotb tests (a `# req:` comment does the same) |
| `trace_tag.py` | Adds `req:` tags to an existing design from its testplan |
| `change_record.py` | Records what the evidence was made from: input hashes, tool versions, knowledge-bank pin, flow commit. Reads the build manifest (`manifest.json`) when there is one, else computes the same. Also the requirement and evidence fingerprints a baseline diff uses |
| `checks/` | The check suite (brief 71): one registry of design checks, one runner, one digest (`python3 -m flow.checks`); the agent's `check` tool and the reset and DOC gates call it. `vivado_checks.tcl` makes the reports a build did not write in one Vivado session, and the reset netlist scan. [docs/check_suite.md](../docs/check_suite.md) |
| `lint_ruleset.py`, `hdl_rules.yaml` | FDA-HDL, the versioned HDL coding standard: each rule's rationale and its Verilator, Vivado and design-standards checks. Waivers go in `designs/<d>/lint/waivers.yaml`. [docs/hdl_coding_standard.md](../docs/hdl_coding_standard.md) |
| `bringup.py` | **F0B.** One command on the attached board: power gate, discover, program base, UART tests, program ILA, ILA captures, still alive; writes `<design>_bringup.json` and `runs/` to `--out` (default the F0B record folder; agent runs pass their own) |
| `hw_discover.py`, `hw_list.tcl` | Find the one JTAG target (refuses if there are several), check it is an xc7a100t, find its UART (FT2232 interface 1, same USB serial); record both in `~/.config/fpga_design_agent/boards.yaml`, outside the repo |
| `program.py`, `program.tcl` | Program a build into SRAM by cable serial, after the `power_ok` gate (report_power total and junction temperature within the limits for the board's power source) and a build-stamp check; flash requests are refused. Also `run_vivado.sh designs/<name> program\|program-ila` |
| `ila_capture.tcl`, `ila.py` | Arm the ILA by Tcl, wait, upload, export CSV + VCD, in step with the UART stimulus; read the CSV back into probe values |
| `manifest.py` | Writes the build manifest (a JSON record of the build's input hashes, settings, tool and commit) and the build ID (an 8-digit hash of the part that can change the bitstream, written into its USR_ACCESS register); `show designs/<name>` computes them without Vivado, `check` verifies them. [docs/reproducibility.md](../docs/reproducibility.md) |
| `bitstream.py` | Reads a 7-series `.bit` as data (header fields, every configuration register write, the USR_ACCESS value, the configuration CRC recomputed); `diff` names every difference between two bitstreams |
| `release.py` | `make` puts one build's bitstream and its evidence into a release bundle with `RELEASE.md` and `SHA256SUMS`; `check` verifies a bundle using only its own files (integrity, not authenticity) |
| `build_cache.py` | Brief 33: decides whether a build reuses the previous build of the same inputs (hit, resume from a checkpoint, or fresh) |
| `result_hash.tcl`, `result_hash.py` | Brief 33: dump and hash a build's placement and routing, to compare builds |
| `hw.py` | Shared hardware pieces: the Vivado hardware-manager runner (same guard rails), `hw_server`, the board file, the power gate, serial redaction |
| `handover.py`, `handover.schema.json`, `doccheck.py` | **Brief 68.** The documentation standard ([docs/documentation_standard.md](../docs/documentation_standard.md)): `handover.yaml` per design (facts; measurement values and record hashes filled from the records by `fill`), rendered as `README.md` (prose blocks kept) and `AGENT.md` (compact, for the agent) with SVG graphics; `doccheck.py --check` checks every design, `ip_lib` entry and results folder (CI). `freshness()` lists stale records and changed files for resume |

## The runner's guard rails (32 GB build PC since 2026-11-04)

- Refuses to start while more Vivado jobs run than `FDA_VIVADO_MAX` allows (default 1) or when `MemAvailable` is below
  `MIN_AVAIL_GB` (default 7), and says why.
- Runs Vivado in a transient user scope: `systemd-run --user --scope -p MemoryMax=6G nice -n 15`, with
  `general.maxThreads` and `synth.maxThreads` set from `FDA_VIVADO_THREADS` (1-8; the runner's default is 2,
  `build.tcl` on its own uses 1; the first does not lower the second) and `chipscope.maxJobs 1` at every thread count
  (the ILA build otherwise synthesises its debug cores in parallel helper processes). On the shared PC,
  `eval "$(_handoff/take_heavy_slot.sh --env "<text>")"` takes a heavy slot and sets `FDA_VIVADO_THREADS`: 4 when the
  other slot runs no Vivado job, 2 when it does. Measured on Vivado 2026.1
  ([results/33_vivado_speed_2026_1](../results/33_vivado_speed_2026_1/results.md)): 1, 2 and 4 threads gave the same placement,
  routing and WNS on the small and mid designs, with peak memory flat (about 2.1 and 2.3 GB); the 36k-LUT CDC rig took 3.9 GB at
  1 thread and was not run with more threads under the 6 GB cap (more threads may need more memory on a large design: run it alone
  with a larger `MEM_MAX` and measure). The old pin of 1 dated from
  the 16 GB PC, where builds above one thread were OOM-killed at 5-6 GB.
- **Build cache** (brief 33, `build_cache.py`): a build whose inputs (sources, XDC and data contents, build.yaml
  settings, every `flow/*.tcl`, the thread count, the Vivado binary, the FDA_XPROBE/FDA_RESULT_HASH/FDA_INCREMENTAL
  switches) match the previous build of the same variant reuses it. If that build already reached the requested
  stage, Vivado is not run and only the gates re-run (`cache_hits` in run.json); if it reached an earlier stage, the
  new build opens its `post_synth.dcp` or `post_route.dcp` and copies that build's reports for the stages it skips.
  The ILA variant starts from the base build's `post_synth.dcp` when the synthesis inputs match. `FDA_BUILD_CACHE=0`
  turns it off. The resumed builds gave the same placement, routing and WNS as fresh builds (results/33_vivado_speed_2026_1).
- **Placer directive** (brief 299, `build.yaml` key `place_directive`; `prepare.py`, `build.tcl`). One of `Default`, `Explore`, `RuntimeOptimized`,
  `Quick`, `ExtraNetDelay_high`, `_medium`, `_low`, `ExtraPostPlacementOpt`, `ExtraTimingOpt`, `EarlyBlockPlacement`, `AltSpreadLogic_high`,
  `_medium`, `_low`, `WLDrivenBlockPlacement` (the names Vivado 2026.1 accepted for `xc7a100tcsg324-1`, measured): `build.tcl` then calls
  `place_design -directive <name>`. **What a user could guess wrong:** (1) the key is absent by default and the build is then the plain
  `place_design`, with no `set place_directive` line in `inputs.tcl`, the same fingerprint as before the key existed (brief 299 rebuilt six builds
  of brief 297 and got its placement and routing hashes); (2) it is **not a seed**: Vivado 2026.1 has no placer seed (no `place_design` option,
  no parameter in `list_param`), so a directive gives a different search, not an independent random draw, and two directives may give the same
  placement (compare the fingerprints, `docs/closure_recipes.md`); (3) the same directive on the same inputs gives the same placement
  (the rebuilds above are the evidence for the default; for a directive, brief 300 built `Explore` twice on one design, cache off, and got the same placement hash after place and after route, the same routing hash and the same WNS both times and equal to brief 299's record of the same build: one directive on one design, two builds, so a repeat is shown for that case and not for every directive or design; the two bitstream files differ in three header bytes, the build time stamp); (4) `Default` is written into the Tcl and
  recorded, and is Vivado's own default; (5) a name outside the list is refused by `prepare.py` before Vivado starts (`AggressiveExplore` is in
  Vivado's help but this part refuses it; the SSI names act only on stacked-silicon parts); another family may accept other names, which a
  maintainer adds after measuring them there; (6) it changes the build ID and the build-cache key (it is in `inputs.tcl`), the manifest records it
  as `settings.directives.place_design`, the build directory has `place_directive.txt` and `gates.json` carries `place_directive` in
  `stages.post_route`; (7) it applies to `place_design` of the full flow only (not `phys_opt_design`, `route_design`, the char flow or the closure
  runners, which have their own settings); (8) agent sessions accept the key (brief 300: `place_directive` is in `BUILD_YAML_KEYS` in `agent/core/tools.py`, and the value is checked by the
  same `PLACE_DIRECTIVES` list, one source, so a name this part refuses, such as `AggressiveExplore`, is refused in a session as well); the closure search
  can try placer directives as candidates (`docs/closure_recipes.md`, "Placer-directive candidates") through its own feature setting, not through this key. Measured use: [results/299_regpair_more_placements](../results/299_regpair_more_placements/README.md); repeat: [results/300_closure_place_directive](../results/300_closure_place_directive/README.md).
- `FDA_INCREMENTAL=1` (off by default; Vivado 2026.1 refuses it under the free Basic licence, `Vivado 12-29181`, measured in
  [results/b100b](../results/b100b/README.md)) runs `read_checkpoint -incremental` against the previous build's
  `post_route.dcp` when the inputs changed; the gates' reference builds never use it. The build ID includes the hash of
  that reference checkpoint, so with `FDA_INCREMENTAL=1` no build is a cache hit or resumes: each one differs from the
  one before ([docs/reproducibility.md](../docs/reproducibility.md)).
- `FDA_RESULT_HASH=1` writes `result_dump.txt` (`result_hash.tcl`) and the placement and routing hashes
  (`result_hash.py`) into run.json, for checking that two builds gave the same result.
- Records in `run.json`: the wall time; the thread count; the cache decision; the scope unit; the largest Vivado
  process's peak RSS (`/usr/bin/time -v`); and, from the scope's cgroup polled every 2 s, the peak anonymous memory
  summed over all its processes (the ILA build spawns helper Vivado processes), the peak charged memory
  (`memory.peak`, page cache included), the peak swap, and how often the cap was reached and whether anything was
  OOM-killed (`memory.events`).
- Variants (`both`) run one after the other.

## Build stamp and build ID

`BUILD_STAMP` (shell register 0x02) is the first 8 hex digits of a SHA-256 over every source and constraint file
(path and content). The same sources give the same stamp, and therefore the same netlist, in any clone; `run.json`
also records the git commit and whether the tree was dirty.

**Build ID**: the first 8 hex digits of the SHA-256 of the build manifest's identity part (`flow/manifest.py`: inputs,
flow scripts, the Tcl settings file with paths normalised, thread count, directives, result-changing switches, Vivado
version). It covers more than the build stamp (the flow, the settings and the tool, not only the sources) and lives in
the bitstream, not the netlist: `build.tcl` sets `BITSTREAM.CONFIG.USR_ACCESS` just before `write_bitstream`, and the
hardware manager reads it back as `REGISTER.USR_ACCESS`. `program.py` compares that value with the manifest after
programming, and `board_check.py` / `bringup.py` read the shell's BUILD_ID register (0x05, protocol 1.1: the same word,
read by the design through `USR_ACCESSE2`) over the UART and compare it, and the build stamp, with the manifest (a 1.0
shell has no BUILD_ID register, so only its stamp is compared); a mismatch stops the run before any board test.
[docs/reproducibility.md](../docs/reproducibility.md)

## Gates (`gates.py`)

Since 04e the checks are grouped by UltraFast stage (AMD UG949 v2026.1; the mapping, thresholds and sources are in
[docs/methodology.md](../docs/methodology.md)). `gates.json` carries `stages` (per stage: `ran`, `pass`, its gates
and the parsed reports), `first_failed_stage`, and the flat `gates` dict (the F0A names for the post-route and
bitstream checks, stage-prefixed names for the rest). A stage whose reports are missing (a build made before 04e)
is `ran: false` and skipped.

| Stage | Gate | Threshold | Source report |
|---|---|---|---|
| `rtl` | `rtl_methodology_no_critical` | `report_methodology` on the elaborated RTL: 0 critical warnings | `methodology_rtl.rpt` |
| `post_synth` | `post_synth_no_unconstrained_endpoints` | the nine `check_timing` categories below all 0 | `check_timing_synth.rpt` |
| `post_synth` | `post_synth_methodology_no_critical` | 0 critical warnings | `methodology_synth.rpt` |
| `post_synth` | `post_synth_drc_clean` | 0 errors, 0 critical warnings | `drc_synth.rpt` |
| `post_synth` | `post_synth_qor_assessment` | `report_qor_assessment` score >= 4 (of 5; UG949 ch. 5: 1-2 have no chance of closing timing, 3 is unlikely to) | `qor_assessment_synth.rpt` |
| `post_synth` | (recorded, not gated) | post-synthesis WNS/TNS, utilisation, clock networks and interaction, high-fanout nets | `timing_summary_synth.rpt`, `utilization_synth.rpt`, `clock_*_synth.rpt`, `high_fanout_synth.rpt` |
| `post_place` | `post_place_hold` | WHS > -0.5 ns after `phys_opt_design` (WNS recorded). Brief 531: a warning with both figures when routing closed it and every path below the limit starts or ends at a pin | `timing_summary_place.rpt`, `hold_paths_place.txt`, `timing_summary.rpt` |
| `post_route` | the table below, plus `power_junction_ok` | `report_power` made for the board's thermal environment (still air, no heat sink) with the junction <= 85 C; post-route QoR score recorded | `power.rpt`, `qor_assessment_route.rpt` |
| `bitstream` | `bitstream_present` (+ `debug_probes_present` for `ila`) | files present | build directory |

The post-route gates (unchanged since F0A):

| Gate | Source report |
|---|---|
| setup WNS ≥ 0 and TNS = 0 | `timing_summary.rpt` (Design Timing Summary) |
| hold WHS ≥ 0 and THS = 0 | `timing_summary.rpt` |
| pulse width WPWS ≥ 0 and TPWS = 0 | `timing_summary.rpt` |
| no unconstrained endpoints (a false path alone does not satisfy `no_input_delay`; see `designs/t1_dimmer_counter/design.xdc`): `no_clock`, `unconstrained_internal_endpoints`, `no_input_delay`, `no_output_delay`, `partial_input_delay`, `partial_output_delay`, `multiple_clock`, `loops`, `latch_loops` all 0 | `check_timing.rpt` |
| DRC errors = 0 and DRC critical warnings = 0 (`NSTD-1`/`UCIO-1` are critical warnings in `report_drc` but stop `write_bitstream`) | `drc.rpt` |
| no critical-warning methodology violations | `methodology.rpt` |
| `post_route_qor_assessment` (routed `report_qor_assessment` score >= 4) | `qor_assessment_route.rpt`. **Not run on Vivado 2026.1 with the free Basic licence tier** (Implflow 47-2944): `build.tcl` writes `qor_unavailable_route.txt`, `gates.json` records `qor_assessment: {available: false}` and the gate is absent, not passed ([docs/methodology.md](../docs/methodology.md#qor-on-basic)). |
| no critical CDC violations | `cdc.rpt` |
| bitstream present (and `.ltx` for the ILA variant) | build directory |

Warnings that do not fail a gate are still listed in the JSON, by rule, so a reader sees them. The post-synthesis
WNS is not gated: UG949 ch. 1 lets a design with a small negative margin continue to implementation, and gives no
number.

The gates are **neutral**: `gates.py` reports the tool's own rule IDs, severities, descriptions and counts, and
the slack numbers, with no advice on how to fix anything, so the agent arms without a knowledge pack learn nothing
from the harness. For a person reading a failed gate, [docs/debug_playbook.md](../docs/debug_playbook.md) explains
each rule ID and what to try (it is never given to the agent in scored runs).

## Hardware steps (F0B)

Every hardware step runs Vivado through `hw.py` with the runner's guard rails (one Vivado at a time, `systemd-run
--user --scope -p MemoryMax=6G`, `nice -n 15`, `general.maxThreads 1`); the hardware manager needs about 1.6 GB, so
its free-memory floor is `HW_MIN_AVAIL_GB` (default 3) instead of 7. `bringup.py` starts one `hw_server` for the
whole run and stops it at the end (it is a wrapper script: the process group is stopped, not just the wrapper).

Rules the code enforces: program only the target whose serial is in the board file, never "the first target";
SRAM only, never flash; a bitstream is not programmed unless it passes the **power gate** `power_ok` (below);
committed files show the cable serial as its last 4 characters and never a `/dev`
path. The on-board tests are pytest tests marked `hw`, skipped unless `--hw-port` is given (see `conftest.py`), so
CI never touches a serial port.

## The power gate (`power_ok`, brief 04c)

`hw.power_ok(build_dir, board)` reads the build's `power.rpt` and passes only if:

| Check | USB power | Wall power |
|---|---|---|
| total on-chip power | <= 0.5 W | <= 2.0 W (interim, until the owner accepts the final limit) |
| junction temperature | <= 85 C | <= 85 C |
| the report's thermal environment | still air (0 LFM), no heat sink | same |

The power source comes from the local board file: `boards.<name>.power_source: usb | wall` in
`~/.config/fpga_design_agent/boards.yaml`. A missing file, board or key, or an unknown value, means `usb` (the
lower limit), so a mistake fails safe; `hw_discover.py` keeps the key when it rewrites the board's entry.
`flow/build.tcl` runs `set_operating_conditions` with the board's `thermal` block from
`boards/<board>/board.yaml` (still air, no heat sink, small 4-7 layer board, 40 C ambient) before `report_power`,
because Vivado's defaults (250 LFM airflow, a medium heat sink, a 10x10 in 12-15 layer board) understate the
junction temperature of a bare board; the gate refuses a report made with the defaults. The derivation of the
limits is in `boards/nexys_a7_100t/power_budget.md`.

## Board self-checks (`board_check.py`, brief 04c)

`python3 flow/board_check.py designs/<name> [--runs 3]`: power gate, discover, program the base build, run the
design's `selfcheck.py` over the UART, check the design is still alive; one JSON per run in
`results/board_v2/runs/`, the last in `results/board_v2/<name>.json`. Used by the read-only peripheral checks
`designs/b2_*` (temperature sensor, accelerometer, flash JEDEC ID).


## The ILA on Vivado 2026.1 with the free Basic licence tier

Measured on 2026.1 Basic on this PC: `create_debug_core` is refused
(Vivado 12-29205), and an ILA IP is allowed, but only **one instance, at most 5 probe ports**, with no width or depth limit
found up to 256 bits by 4096 samples. So the ILA build (`flow/debug.tcl`, `insert_ila_ip`, the default; `FDA_ILA_INSERT=core`
selects the old `create_debug_core` path for a tier or version that allows it):

- packs the probes of `probes.yaml` into at most 5 ports (`flow/prepare.py` `pack_probes`: a `group` key names a port, else
  1-bit probes share `flags` and wider ones `data`) and writes `probe_map.txt` with each probe's port, offset and width; the host
  side (`flow/ila.py`, `flow/bringup.py`, `flow/ila_capture.tcl`) cuts the named probes back out, so designs and gates still see
  every named probe;
- keeps one clock domain: a probe whose optional `clock` differs from `ila.clock_net` is refused, and no CDC path is added for debug;
- fixes the `.ltx` (`flow/ltx_fix.py`) where `write_debug_probes` loses the name of a bus bit, and fails the build on any gap;
- passes the build only if the debug hub's TCK crossings are timed as asynchronous (`ila_hub_crossing_async`, from
  `clock_interaction_route.rpt`). The hub's own constraint script prints CRITICAL WARNINGs on this route; the exception gate lists
  those from the hub's `xsdbm_*.xdc` as `EXC-XDC-DEBUG-HUB` (info) only in an ILA build, and every other message still fails.

`report_qor_assessment` is also not run on the Basic tier, so the `post_route_qor_assessment` gate is absent (see the gate table).
