# The check suite (brief 71)

One agent tool, `check`, runs every design check through one registry (`flow/checks`) and returns a compact digest. The
same registry is called by the sign-off gates (the reset gate in `flow/gates.py` and the DOC gate), so a finding means
the same thing in the Designer's loop and at sign-off. Measured results, seeded faults and token sizes:
[results/71_check_suite](../results/71_check_suite/README.md).

## Interface

Agent tool (offered to the Designer, record key `rtl`, at stages 1 to 9):

```
check(names=["all"], scope="auto", level="standard", variant="base")
```

Command line (same code):

```
python3 -m flow.checks designs/<d> [--names all|resets,cdc,...] [--scope auto|rtl|synth|route]
                       [--level summary|standard|detail] [--variant base|ila] [--vivado never|auto] [--json OUT] [--list]
```

| Argument | Values | Meaning |
|---|---|---|
| `names` | `all`, or any of the checks below | `all` runs every check whose scopes include the scope and that applies to the design (`fsm` needs `verif/fsm.yaml`, `gt_plan` a `link:` section in spec.yaml, `doc` a `handover.yaml`, `axi_profile` a generated `*_regs.sv` or an `interfaces:` section in spec.yaml); the digest lists the ones left out and why. A named check always runs. |
| `scope` | `rtl`, `synth`, `route`, `auto` | `rtl`: the sources only. `synth`/`route`: the build's reports in `build/<variant>/` for that stage. `auto`: the latest stage the build reached. |
| `level` | `summary`, `standard`, `detail` | findings shown per check in the digest: 0, 5 or 30. The full result always has all of them. |
| `variant` | `base`, `ila` | which build directory is read. |
| `--vivado` (CLI) | `never` (default), `auto` | whether the CLI may start the one Vivado session; the agent tool always may (through the session's runner, memory-capped). |

## The registry

| Check | Decided by | Scopes | What it reads |
|---|---|---|---|
| `lint` | ours (Verilator) | rtl, synth, route | Verilator `--lint-only -Wall`; in a session the `lint` tool unchanged (Icarus elaboration, FDA-CON-8/9) |
| `standards` | ours | rtl, synth, route | `flow/standards_check.py`; post-synthesis rules at synth/route |
| `resets` | AMD reports and ours | rtl, synth, route | source part (elaboration); AMD LUTAR/DPIR/DPOR/RMIR/RMOR/RROR/ROAS/REQP-1840 rows and report_cdc's reset rows; our netlist scan `reset_scan_synth.tsv` |
| `cdc` | AMD report and ours | synth, route | report_cdc (Critical rows fail) and, after synthesis, `flow/cdc_structure.py` |
| `methodology` | AMD | rtl, synth, route | report_methodology: Critical Warnings fail, Warnings are advisory |
| `drc` | AMD | synth, route | report_drc: Errors and Critical Warnings fail; CFGBVS-1/2 (a Warning in the report) also fail when the build's board has a confirmed configuration voltage in `boards/<board>/board.yaml` (brief 105A, `flow/constraint_gates.py`, gate `config_voltage_declared`) |
| `exceptions` | ours | synth, route | `flow/exceptions_check.py` through `flow/gates.py`'s own helper |
| `io` | ours | synth, route | `flow/io_check.py` through `flow/gates.py`'s own helper; at route also the I/O-block packing of every register marked `IOB TRUE` (`flow/iob_check.py`, brief 129, codes `IOB-NOT-PACKED`, `IOB-MARK-ORPHAN` (a marked register that is not in the I/O logic); advisory `IOB-UNMARKED`), with the cell and Vivado's reason |
| `constraint_scope` | ours | route | advisory, never blocks (brief 105A): `set_clock_groups -asynchronous` over a clock pair that report_clock_interaction shows with endpoints between the clocks (`XDC-ASYNC-PATHS`), or one command whose groups cover every clock (`XDC-ASYNC-ALL`); `flow/constraint_gates.py` |
| `xpm_sim` | ours | rtl, synth, route | advisory (brief 105A): an `xpm_cdc_*` instance with `SIM_ASSERT_CHK` not 1 (`XPM-SIM-01`); the build's own source list; `xpm_cdc_async_rst` has no such parameter |
| `fastpath` | ours | rtl, synth, route | advisory (brief 190, `flow/checks/wide_index.py`): a data-dependent shift (`FAST-SHIFT-01`) or index (`FAST-INDEX-01`) of a vector of at least 32 bits, in a module declared fast-path (`architecture.yaml` `fast_path: [module, ...]`, or a `// fda:fast_path` comment in or just before the module); a design that declares none gets no findings. A text scan, not an elaboration: widths come from literals, parameters and `$clog2`, and a width it cannot evaluate is counted in the digest as not judged |
| `clocking` | AMD reports and ours | synth, route | CLKC methodology rows; MMCM/PLL VCO and PFD ranges (`flow/cmt_check.tcl`) |
| `clock_mux` | ours | synth, route | brief 208, `flow/clock_mux_check.py` on `flow/clock_mux_dump.tcl` (one Vivado-session report) and report_clock_interaction: a LUT on a clock path (`CLKMUX-LUT`), mux modes still timed against each other (`CLKMUX-NO-GROUPS`), a clock group, false path or ignored pair between an input clock's own registers and another mode on the mux output (`CLKMUX-SRC-GROUPED`), a BUFGCTRL chain longer than the cascade ring (`CLKMUX-CASCADE`); advisory `CLKMUX-CASE`, `CLKMUX-CE-SELECT`, `CLKMUX-STOP`, `CLKMUX-CASCADE` (deep 4:1), `CLKMUX-UNTRACED` (no register found on the mux output); see [results/208](../results/208/README.md). Brief 514: also a stage gate, `post_synth_clock_mux_clean` and `clock_mux_clean`; `clock_mux_check.judge` gives the verdict of both, every build writes the dump, and a lint waiver does not make it pass |
| `pins` | ours | rtl, synth, route | brief 515, `flow/pin_checks.py` on the elaborated RTL: a serial input sampled before the device can have sent the bit (`PIN-READ-EARLY`, `PIN-READ-FIRST`), a serial clock, select or strobe that can glitch (`PIN-GLITCH`), an open-drain line driven high (`PIN-DRIVEN-HIGH`). At route, with the FPGA's own pin delays. Also the stage gates `post_synth_serial_reads_in_time`, `post_synth_pins_driven_cleanly` and `serial_reads_in_time`, by the same functions, and a lint waiver does not make it pass. What the data sheet must give is asked for by name ([verification.md](verification.md)) |
| `dsp_ram_mapping` | AMD | synth, route | DPIP/DPOP/SYNTH/RBOR/DPIR/DPOR/RMIR/RMOR/RROR rows; DSP and RAM utilisation |
| `dsp_regs` | ours (advisory) | synth, route | brief 185: a DSP slice with no multiplier or output register at a period the measured limits (`flow/dsp_regs_limits.json`) say it cannot meet; a period below the slice's own minimum; AMD's DPIP/DPOP rows. Reads `dsp_cells*.txt` written by `flow/build.tcl` |
| `control_sets` | AMD and ours | synth, route | report_control_sets (count of unique control sets); ULMTCS rows; brief 204a: the three bands of UG949 Table 17 against the device's capacity (CLB registers / 8 from report_utilization): `RPT-CS-01` advisory from 7.5 %, `RPT-CS-02` gate above 15 % ("reduction required"), the fixes in the message |
| `logic_levels` | ours on AMD reports | synth, route | brief 204a, [report-driven checks](report_gates.md): `RPT-LL-01` advisory, the logic-level distribution of `report_design_analysis -logic_level_distribution` against each clock's requirement (13 levels or more at 125 MHz and below, 6 or more above); `RPT-LL-02` gate, a post-synthesis setup path that still fails with its net delay taken out (UG949 p.200) |
| `clock_tree` | ours on AMD reports | synth, route | brief 204a: `RPT-CLK-01` advisory, a global buffer driven by another buffer (cascaded) or a clock routed through fabric (`report_clock_utilization`, `report_clock_networks`); `RPT-CLK-02` advisory, setup uncertainty over 100 ps, hold uncertainty over 200 ps, hold skew over 300 ps, skew over 500 ps on a violated setup path, from the timing paths |
| `fanout` | ours on AMD reports | synth, route | brief 204a: `RPT-FO-01` advisory, a non-clock net with more than 5000 loads, more than 200 on a clock above 125 MHz, or more than 100 above 250 MHz (UG949 p.75), with the guide's fixes (not a gate on `MAX_FANOUT`) |
| `synth_log` | ours | synth, route | brief 204a: the build's `vivado.log`: `RPT-LOG-01` advisory (sequential elements and unconnected registers removed, by message id), `RPT-LOG-02` advisory (a message cut off at the tool's 100-message limit; `flow/build.tcl` now sets `messaging.defaultLimit` to 100000), `RPT-LOG-03` **gate** (brief 203: the build sets a generic that the top does not have, so Vivado only warns `Synth 8-3301` and the value never reaches the design; the flow's own `BUILD_STAMP` is listed, not gated) |
| `congestion` | ours on AMD reports | synth, route | brief 204a: `RPT-CONG-01` advisory (placer or router congestion region of 16x16 or larger in the log, or level 4 or more in `report_design_analysis -congestion`; short-interconnect share over 5 %); `RPT-CONG-02` advisory (average utilisation over 75 %; LUT over 60 % beside block RAM or DSP over 80 %; LUT combining over 40 % in a congested window) |
| `ip_status` | AMD report | synth, route | brief 204a: `report_ip_status` (written by `flow/build.tcl` after synthesis when the session holds IP, such as the ILA): `RPT-IP-01` gate for an IP that is locked or not up to date; applies only to a build with that report |
| `fsm` | ours | rtl, synth, route | `flow/fsm_coverage.py` on the VCDs under `build/verif` |
| `axi` | ours | rtl, synth, route | `flow/amd_ip_notes.py` (brief 69): AMD AXI4-Lite IP next to our register blocks; advice only |
| `axi_profile` | ours | rtl, synth, route | `flow/checks/axi_profile.py` (brief 73): each generated AXI4-Lite register block regenerated from its map under the design's `interfaces:` profile and compared with the file; mixed profiles, old blocks and AMD IP beside a strict block flagged; see [hwsw.md](hwsw.md#interface-profiles-brief-73) |
| `dma_coherency` | ours | rtl, synth, route | `flow/checks/dma_coherency.py` (brief 241, advisory, suite-only): a design that reaches PS memory through a non-coherent HP port (named in spec.yaml `dma.ps_memory_port` or found in the sources) without a `dma.cache_contract` gets `DMA-COH-01`; a `hardware_coherent` contract on non-coherent ports gets `DMA-COH-02`; needs a PS port name or a `dma:` section to apply |
| `portable` | ours | rtl, synth, route (in an `all` run only when `rtl.target` is portable; by name an advisory view) | brief 268, `flow/checks/portable.py`: a text scan of every HDL file (vendor primitive or macro `PORT-PRIM`, synthesis attribute `PORT-ATTR`, initial value or `initial` block `PORT-INIT`, simulation-only construct `PORT-SIMONLY`, tri-state `PORT-TRISTATE`, an override with no reason `PORT-OVERRIDE`) and a Yosys elaboration (state register with no reset `PORT-RST`, wrong reset style `PORT-RSTSTYLE`, a memory outside `<name>_mem` `PORT-MEM`, a register-to-register path between two clocks outside `<name>_sync` `PORT-SYNC`, a clock made in logic `PORT-CLKGATE`); gate when the target is portable, advisory otherwise; not waivable by `lint/waivers.yaml` (a recorded override reason is the way); see [agent.md](agent.md#portable-rtl-for-systems-that-are-not-fpgas-brief-268---target-portable-rtltarget-fpga-is-the-default) |
| `portable_synth` | ours (Yosys) | as `portable` | brief 268: `synth -top` with no FPGA mapping and `check -assert`: unknown module (a vendor primitive) `PORT-SYNTH-UNKNOWN`, latch `PORT-SYNTH-LATCH`, unmapped cell `PORT-SYNTH-UNMAPPED`, multiple driver, loop or undriven signal `PORT-SYNTH-CHECK`, `$initstate` `PORT-SYNTH-INITSTATE`; writes `build/checks/portable_synth.json` (cell counts, `<name>_mem` wrappers apart, an illustrative gate-equivalent estimate); not offered to the Designer by name (the stage-2 gate runs it for a portable run) |
| `gt_plan` | ours | rtl, synth, route | `flow/gt_plan.py` (brief 56A): every reason the spec's link cannot be built |
| `constants` | ours | rtl, synth, route | `flow/derived_constants.py` (brief 106): the shell design ID derived from the spec's quoted string, spec identity words, and the board clock period, checked against the RTL and XDC; writes `build/derived_constants.json`. **Also an exit gate (brief 82P4):** stages 2 and 3 run it and `exit_check` fails on a blocking finding (`CONST-ID-01`, `CONST-CLK-01`), sending the RTL role (the constraints for the clock) the finding and skipping Vivado that visit; advice findings never fail the stage. **Brief 82P6:** at the clarify exit `spec_yaml_findings` compares spec.yaml's `parameters.DESIGN_ID` (`CONST-ID-03`) and a `clocks` entry on the board oscillator port (`CONST-CLK-02`) with the same derivations and fails the clarify stage on a mismatch; a `CONST-ID-01` still present at the next stage-2 visit is also routed to the Modeller and the Verifier when their files write the wrong value as a design ID (a heuristic: a line with the value and a design-ID word), and to the clarify stage when spec.yaml does |
| `stale` | ours | synth, route | `flow/stale_check.py` (brief 106): build and simulation evidence whose inputs changed since it was made (`build/lineage.json`, the build manifest); the simulation evidence (`sim`) does not depend on constraint files, so an XDC edit makes a build stale but never the simulation (brief 334), and a README or handover that cites a build that is not current; takes no waivers |
| `doc` | ours | rtl, synth, route | the DOC gate (`agent/graph/document.py` `doc_gate`, brief 68) |

`python3 -m flow.checks --list` prints the registry from the code.

## Where the knowledge lives

- How to detect: the check's code (`flow/checks/`, and the checker it wraps).
- What a violation is, why, the one-line fix and the waiver policy: `flow/hdl_rules.yaml` (FDA-HDL v1.3). Every code a
  check can raise maps to a rule there, and every rule is covered by a check or marked `manual`
  (`flow/tests/test_71_check_suite.py` fails otherwise).
- The background: the KB skill each rule names (`skill`), shown in the digest.

## Verdicts, and what a user could guess wrong

- **`pass`** means every part of the check that ran found nothing blocking. **`PARTIAL`** in the digest (`incomplete`
  in the JSON) means a part could not run, for example the reset netlist scan with no Vivado; the suite's overall verdict
  is then not a pass. **`not run`** always carries its reason.
- **A check that cannot read a language says so (brief 153).** On a design with VHDL, a part that has no VHDL reader is `PARTIAL` or
  `not run` with "no reader for .vhd (...)", never a clean pass. The lint of a VHDL design is GHDL's, listed under the tool name
  `verilator` with the code `GHDL` (rule HDL-LINT-00); the `constants` check is `PARTIAL` when it cannot read the quoted design ID's binding.
  Which check reads what: `python3 -m flow.sources --help`, and [vhdl.md](vhdl.md).
- **Advisory findings never fail a check**: in the checks that mirror a stage gate (methodology, drc, cdc), Warnings
  are advisory because the gates fail only on Critical Warnings (or Errors); Advisory and Info rows and the `axi` notes
  are advisory everywhere. **The `resets` check is stricter**: AMD's reset rows at Warning (LUTAR-1, DPIR, DPOR, CDC-8)
  block there, because the house rule forbids what they describe.
- **A waiver never makes a gate-mirroring check pass** (methodology, drc, cdc, exceptions, io, clock_mux): a waived blocking row is
  shown as waived "the stage gate still fails on it", and the check fails as the gate does.
- **synth and route scopes read the build, not the current RTL.** After an RTL change, build again before trusting them.
  Reports the build already wrote are read, not re-run.
- **The route scope reads the post-synthesis reset scan** (`reset_scan_synth.tsv`): resets do not change in
  implementation.
- **Builds before brief 71 have no reset scan.** For those the reset gate is absent (as before), and the `resets` check is
  PARTIAL unless the one Vivado session makes the scan from `post_synth.dcp`.
- **One Vivado session per call.** Every report the requested checks need and the build did not write
  (`reset_scan`, `cmt`, `control_sets`, `qor_suggestions`, or a missing AMD report) is made in one session on the
  checkpoint, in sequence, under `systemd-run ... MemoryMax=6G`, one thread, refused while another Vivado job runs
  (`FDA_VIVADO_MAX`). A report Vivado refuses (a licence tier) is recorded as `<name>.not_run.txt` with Vivado's message
  and its check says so; a partial file is never read.
- **Waivers** are the coding standard's (`lint/waivers.yaml`: rule, match over the finding key, reason, owner, date),
  except for `resets` and `doc`, which take no waivers: the Designer may write `lint/`. A reset exception is an
  architecture decision, frozen at approval: `architecture.yaml` `reset.synchronisers` (modules allowed an asynchronous
  reset) and `reset.async_inputs` (top-level ports from an external device whose reset is asynchronous).
- **Vendor IP** internals are left out of the reset rules: cells under one of the build's IP cores
  (an ancestor module named exactly as an IP in `build/<variant>/ip/`) or under a named XPM macro (`xpm_cdc_*`,
  `xpm_fifo_*`, `xpm_memory_*`). A user module is never vendor by its name alone. A LUT outside the IP driving an
  asynchronous reset inside it is still RST-LUT-01. A user source that defines a module named like a recognised
  synchroniser (`reset_sync`, an XPM macro) is reported, unless architecture.yaml declares it.
- **Latches** (LDCE/LDPE) and IDDR/ODDR with SRTYPE ASYNC count as asynchronous resets. Other primitives with
  asynchronous resets (SERDES, FIFO) are not scanned.
- **A module is exempt as a synchroniser by name and structure**: its name is in the recognised set and it contains an
  `xpm_cdc_async_rst`/`xpm_cdc_sync_rst` instance or an ASYNC_REG register (scan column `sync_struct`). It is not checked that the
  chain drives the reset.
- **A synchronous reset the tool folds into the D logic** (typically one-bit registers) has no reset pin and is not seen by the
  reset scan; a cross-domain one shows as CDC-1 in `report_cdc`, which the `cdc` check blocks on.
- **A register whose reset comes from a register with no timed clock** cannot be judged for HDL-RST-04: the check is
  PARTIAL (`netlist_clocks`) and says how many; constrain every clock.
- **A reset made by logic (a LUT) from several registers** is not traced back to them for HDL-RST-04 (a known gap).
- **A session's reports older than the checkpoint are not read**: after a rebuild the next call makes them again.
- **The source part reads the current RTL; the netlist and AMD parts read the build.** After an RTL edit, rebuild before
  reading the two together.
- **Heavy slots**: the agent's `check` tool, like its `build` tool, starts Vivado through the session's runner without
  taking a heavy slot; the script refuses while `FDA_VIVADO_MAX` Vivado jobs already run (a check-then-start test, not a
  lock). A person running `--vivado auto` on the shared PC takes a slot first.
- **The reset source part is elaboration, and fails closed** (brief 71B; three review rounds broke the earlier text scanner,
  which is gone). Every file of the build's source list (flow/prepare.py's expansion, so `rtl/**/*.sv` recurses) is read by
  Yosys with the `slang` plugin (SystemVerilog: preprocessing, `include`, macros, `ifdef` with the build's `defines`,
  generate, parameters, elaboration of the top) or the `ghdl` plugin (VHDL), `proc` lowers the processes, and the
  storage cells are judged: every flip-flop or latch with an asynchronous control (`$adff`, `$aldff`, `$dffsr`, `$adlatch`
  and the AMD primitives FDC/FDP/FDCE/FDPE/FDCPE/LDC/LDP/LDCE/LDPE with their `_1` variants, read as blackboxes with their pin
  lists), a latch whose enable or data depends on a reset-named signal, and one root reset signal used in both polarities
  (synchronous reset pins are recovered with `opt_dff`). Each cell is mapped back to its source line by the tool's `src`
  attribute, and the reset net is traced up through the hierarchy and through buffers and inverters to a top-level port or a
  register. Only what the top module instantiates is judged (a module nothing instantiates is not built).
  The source part is PARTIAL, never a pass, when the tool is missing, a file of the list is not read (a pattern that matches
  nothing, a directory, a file of another kind such as `.svp`), a header (`.svh`, `.vh`) is listed without any module source,
  or the elaboration fails: the part then names the tool's message (`source`). A design the front end rejects, such as a block
  with two asynchronous resets, an asynchronous edge without a reset test, an unsynthesisable timing control, or a
  reference to an undeclared signal, is therefore PARTIAL with the reason, which is the honest answer. Modules the build
  does not define (XPM, IP, other unisims) are read as empty blackboxes declared from their instantiation sites; only the
  flip-flop and latch primitives carry their real ports. The tool is the OSS CAD Suite (`FDA_OSS_CAD` or
  `~/.local/opt/oss-cad-suite`, then `PATH`), pinned to release 20261112 (`flow/checks/elab.py`, `PIN_YOSYS`); CI installs it in the
  `reset-elab` job. Polarity is judged on the elaborated source too, so the `polarity` part is "ran" when the source part ran.
  The sign-off gate `post_synth_resets_clean` reads the findings of all parts but is not made false by a PARTIAL source part: its
  netlist part is the one that decides, and the netlist attack results (`results/71b_netlist_attack/`) show what it does and
  does not catch.
- **What the source part still cannot see** (the independent re-review of 71B, after its HIGH findings were closed; two of its
  MEDIUMs were closed in brief 80): polarity is not judged for a reset value that is not a constant, nor for a reset folded
  into other logic (`~(rst|rst2)`, a multi-bit compare), which is a distinct root. Modules the tool declares itself (XPM, AMD primitives
  and build IP by name) are never judged inside; any other module the build does not define makes the part PARTIAL, as does a
  `blackbox` attribute on a user module, a VHDL entity with several architectures or a configuration. The elaborator rejects a few
  constructs Vivado accepts (for example `$rtoi` in dds_awg, so `b65a_axil_soc` reads PARTIAL at scope rtl): PARTIAL is the honest answer.
  Every latch is treated as an asynchronous element, whatever its signals are called.
- **Closed in brief 80.** A combinational feedback loop inside one module (`assign q = rst ? 0 : (en ? d : q)`, cross-coupled
  gates) is stored state with no storage cell: it is reported as an asynchronous latch (HDL-RST-01), also inside a declared
  synchroniser. Loops that pass through a module instance are not followed (each module is judged alone). A declared synchroniser
  still exempts its subtree, but only for storage that carries `ASYNC_REG` (on the cell or on the net its Q drives): any other
  asynchronous flop or latch inside it, a decoy next to the real stages, is reported ("inside a declared synchroniser but not an
  ASYNC_REG stage"). The case `sync_via_substring` (a declared module with an `xpm_cdc_async_rst` and its own unmarked asynchronous
  flop) was recorded as clean before this and is now HDL-RST-01.
  On a board that Quartus builds, Altera's mark (`altera_attribute` with `SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS` or `FORCED`) counts as `ASYNC_REG` does,
  in both rules (brief 471). On every other board it does not count.
- **`reset.async_inputs` exempt the nets they name**, wherever those nets are used: a flop in a submodule whose reset input is
  wired (through ports, buffers and inverters) to a declared top-level input is exempt, as in the netlist rule; a reset that
  is computed (`a & b`), registered, or an undriven internal signal of the same name is reported.
- **A declared synchroniser exempts its whole subtree**, so it must look like one: a module in `reset.synchronisers`
  with no `ASYNC_REG` register and no `xpm_cdc_*` instance is reported. The shell's `reset_sync` is exempt by its file
  (`shell/rtl/reset_sync.sv`), not by its name.
- **Polarity (HDL-RST-02) is judged on the netlist.** The source rule sees simple tests (`!r`, `~r`, `r == 0`,
  `r === 1'b0`, extra parentheses, any `if` of a clocked block, aliases through `assign a = ~b`) on reset-like names
  (rst, reset, clr, clear) within one module. Without a netlist scan the `polarity` part is "not run", so the check is
  PARTIAL at scope rtl, never a clean pass.
- The full result is `build/checks/<variant>/<scope>.json` (named in the digest's first line); the tool never returns it
  whole.

## The reset rules (FDA-HDL v1.1 onwards, owner rule of 2026-11-13: resets are synchronous)

| Rule | Ours | AMD (Vivado 2026.1, verified) |
|---|---|---|
| HDL-RST-01 asynchronous reset only in a synchroniser or from a declared external input | RST-ASYNC-01 (netlist FDCE/FDPE; source sensitivity list) | ROAS-1 (both asynchronous set and reset) |
| HDL-RST-02 one polarity per reset | RST-POL-01 (netlist: one root, both polarities, FD and DSP/RAM reset pins), RST-POL-02 (source); a measured level that the source shows to be no reset is a warning (brief 519) | none |
| HDL-RST-03 no asynchronous reset on DSP or block-RAM registers, none driving a block-RAM control pin | RST-DSPRAM-01 | DPIR-1, DPIR-2 (methodology), DPIR-3, DPOR-1..3, REQP-1840 (DRC), RMIR-1, RMOR-1, RROR-1 (Advisory) |
| HDL-RST-04 a reset enters each clock domain through a synchroniser | RST-CDC-01 (a reset register on one clock resets registers on another; a device pin reaches registers directly) | CDC-7, CDC-8 (report_cdc) |
| HDL-RST-05 no logic drives an asynchronous reset | RST-LUT-01 | LUTAR-1 |
| HDL-RST-06 AMD IP gets the reset it needs (advice, never a failure) | RST-IP-01 (`flow/amd_ip_resets.py`: the IP found in scripts, block designs and sources, with its reset port, polarity, internal style and what to provide) | none |

AMD ids were checked against `get_methodology_checks` and `get_drc_checks` on Vivado 2026.1
(`results/71_check_suite/rule_catalogue_2026_1.tsv`); report_cdc has no catalogue command, so CDC-7 was confirmed by a
seeded design that produced it.

## Adding a check

A check is one `register(Check(...))` call in `flow/checks/__init__.py`: a name, its kind (`source`, `records` or
`vivado`), the scopes `all` runs it at, the codes it can raise under their `hdl_rules.yaml` tool key, a one-line summary,
the run function (it gets a `Ctx` with the design, scope, build directory and `report(name)`, and returns findings), the
Vivado reports it needs (if any), and optionally `applies(design)` and `waivable`. Then add the rule(s) to
`flow/hdl_rules.yaml` with `fix` and `skill`, and the name to `CHECK_NAMES` in `agent/core/tools.py` (the tool's enum;
a change to the model-facing schema is a golden re-pin). Brief 73's `axi_profile` check is that: a source check over the
design's interface profiles (`flow/checks/axi_profile.py`), codes under the `axi_profile` tool key, rules `HDL-IF-04` to
`HDL-IF-06`, the name in `CHECK_NAMES` (schema 1.12.1, one golden re-pin).
