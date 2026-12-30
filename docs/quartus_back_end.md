# The Quartus back end (MAX 10 on the DE10-Lite)

Brief 351 added a second vendor's flow behind the same build entry point and the same `gates.json` schema as the Vivado flow. It builds
designs for the Terasic DE10-Lite (MAX 10 `10M50DAF484C7G`) with Quartus Prime Lite 25.1std. Brief 352 made the
agent's stages follow the board's vendor, so the agent can target this board; the programming and bring-up path is built and tested in CI against a fake programmer and a fake serial port (brief 353), and no
results for this path are published. How well the agent
does on it is not published (next paragraph), and a pass on this board covers fewer checks than a Vivado pass: see "What a run is not judged on".

**Published figures.** The Quartus Prime licence (section 2.2.8) does not allow anyone to publish or disclose the results of
benchmarking or testing the software without Intel's prior written permission. So this repository holds the code, the board file, the
proof designs and synthetic test fixtures, but no Quartus measurements: no wall times, memory peaks, utilisation, timing slack, gate
outcomes of real builds or report excerpts. Run the flow to get them locally.

## How to run it

```
flow/run_vivado.sh flow/quartus/proof/de10_t1_gray_stepper          # the usual entry point; the board file sends it to Quartus
flow/quartus/run_quartus.sh flow/quartus/proof/de10_t1_gray_stepper # the same, directly
FDA_QUARTUS_DRYRUN=1 flow/run_vivado.sh <design>                    # write the project only (no Quartus)
python3 -m flow.quartus.gates <design>/build/base                   # re-run the gates on an earlier build
```

On the shared PC a Quartus compile is a heavy job: take a slot first (`_handoff/take_heavy_slot.sh "<prefix>: ..., peak 2G"`) and release
it after the batch. The runner caps itself at `MEM_MAX` (default 3G) in a systemd scope under `nice 15`.

Settings (environment): `FDA_QUARTUS_ROOT` (default `~/altera_lite/25.1std/quartus`), `FDA_QUARTUS_THREADS` (1-4, default 1; Quartus's
NUM_PARALLEL_PROCESSORS), `MEM_MAX` (default `3G`), `MIN_AVAIL_GB` (default 4; below it the runner exits 69 without running, like
`run_vivado.sh`), `FDA_QUARTUS_DRYRUN=1`.

`FDA_STOP_AFTER` (brief 352): `rtl` elaborates only, `synth` stops after synthesis and the structure checks, anything else runs to the `.sof`.

Only the `base` variant exists. `ila`, `both`, `program` and `program-ila` are refused with a message: there is no Signal Tap variant,
and this script only builds (loading is `flow/bringup.py`'s, below).

## How a design is dispatched

`flow/run_vivado.sh` first asks `flow/vendor.py` which flow builds the design. The design's board comes from `build.yaml` (`board:`, or
the one board whose part it names, as `flow/prepare.py` finds it); the board file's `flow:` key names the vendor. Only
`boards/de10_lite/board.yaml` has `flow: quartus`; a board without the key is a Vivado board, so every earlier design is built exactly
as before. If `flow/vendor.py` fails, `run_vivado.sh` stops with a message rather than guessing.

## What the project generator does (`flow/quartus/project.py`)

From `build.yaml` (the keys the Vivado flow reads: `top`, `part`, `board`, `sources`, `constraints`, `generics`) and
`boards/de10_lite/pins.yaml` it writes `build/base/<top>.qpf` and `<top>.qsf`:

| What | How | What could surprise you |
|---|---|---|
| Device and family | from the board file | a `part` in build.yaml that is not the board's part is refused |
| Sources | `.sv` SYSTEMVERILOG_FILE, `.v` VERILOG_FILE, `.vhd`/`.vhdl` VHDL_FILE; `.svh`/`.vh` are left to `include | another extension is refused |
| Constraints | every `.sdc` as SDC_FILE | an `.xdc` is refused (Quartus would ignore it and leave the design unconstrained). The agent writes design.sdc on this board (below) |
| Pins | one `set_location_assignment` and one `IO_STANDARD` per bit of every top-level port whose name is in the board's pin list | a port the board does not have gets **no** location: it is listed as `unassigned_ports` in `prepare.json` (one bit of a group may be declared as a scalar port: `KEY0` for `KEY[0]`, `ARDUINO_IO0` for `ARDUINO_IO[0]`), the fitter places it where it likes, and the `pins_assigned` gate fails |
| Port names | the top's ports must use the pin list's names (`MAX10_CLK1_50`, `KEY[1:0]`, `SW[9:0]`, `LEDR[9:0]`, `HEX0[7:0]`..`HEX5[7:0]`, `GPIO[35:0]`, `ARDUINO_IO[15:0]`, `ARDUINO_RESET_N`) | the port parser reads ANSI headers with integer ranges only; anything else stops with a message rather than leaving a port out |
| Generics | build.yaml `generics` as `set_parameter`; `BUILD_STAMP` (when the top has it) as a **decimal** integer | Quartus 25.1std reads `32'h...` given to `set_parameter` as a string (a 96-bit value truncated to 32), so the hex form would not reach the register |
| Build stamp | the first 8 hex digits of the SHA-256 over every source and constraint (path and content), the same formula as `flow/prepare.py` | |
| Synchroniser marks | the shared shell's `sync2` and `reset_sync` registers get `SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS`, by entity, when the build uses those files | the shell's source is not changed: its hash is in frozen records. Quartus ignores the `ASYNC_REG` it carries. A design marks its own synchronisers in its RTL (below) |
| Unused pins | `RESERVE_ALL_UNUSED_PINS_WEAK_PULLUP "AS INPUT TRI-STATED WITH WEAK PULL-UP"` | written down so it is not a tool default nobody chose |
| Timing corners | `TIMING_ANALYZER_MULTICORNER_ANALYSIS ON` | |
| MAX 10 configuration mode | `INTERNAL_FLASH_UPDATE_MODE "SINGLE IMAGE WITH ERAM"` (single image with memory initialisation) | in the default mode the assembler refuses a design with initialised memory (a ROM); the mode only shapes the configuration-flash image, which is never programmed here |

## What the runner records (`flow/quartus/run_quartus.sh`)

`build/base/run.json`: exit code, wall time, `quartus_sh`'s peak RSS (`/usr/bin/time -v`; the flow's tools run as children, so this
is the largest single tool, not their sum), the scope's peak charged and anonymous memory, swap and cap hits (cgroup, polled every 2 s,
as `run_vivado.sh` does), the Quartus version, the git commit, the build stamp, and the `.sof` file with its size and SHA-256. The SHA-256
is what the stage-9 hardware approval is bound to (brief 352). The assembler also writes a `.pof` (the configuration flash image);
it is a by-product and must never be programmed without the owner's explicit yes (house rules); this flow has no option that writes it.

There is no build cache on this path: every run rebuilds from scratch (`build/base` is removed first).

## The gates (`flow/quartus/gates.py`)

`gates.json` has flow/gates.py's shape (`pass`, `first_failed_stage`, `gates`, `warnings`, `stages.<stage>.{ran, gates, pass}`,
`timing` with `wns_ns`/`tns_ns`/`whs_ns`/`ths_ns`/`wpws_ns`/`tpws_ns`, `utilization`, `bitstream`), plus `vendor: "quartus"`,
`quartus_version` and `not_judged`. A check Quartus cannot make is listed in `not_judged` (and in its stage's `not_judged`) with the
reason, printed as `n/a`, and is never in `gates`: it is not a pass. A build made by the runner (with `run.json`) whose report is
missing fails the gate that reads it.

| Vivado gate | Quartus gate | Same meaning | What the Quartus gate reads |
|---|---|---|---|
| `rtl_methodology_no_critical` | not judged | n/a | Quartus Standard/Lite has no methodology check on the elaborated RTL |
| (synthesis failure stops the flow) | `post_synth_analysis_ok` | n/a | `<top>.map.rpt` Analysis & Synthesis Status is Successful |
| `post_synth_no_unconstrained_endpoints` | same name | partly | the Timing Analyzer's unconstrained-path report on the netlist after synthesis (`post_map.sta.rpt`), every count 0 |
| `post_synth_cdc_no_critical`, `post_synth_cdc_structure_clean` | `post_synth_cdc_synchronised` | partly | Design Assistant's clock domain crossing rules D101 and D103, on a stand-in family (below). A finding is open after synthesis and answered by the routed netlist ("The netlist decides", below). It is a rule check on structure, not Vivado's CDC report, so the Vivado gates stay in `not_judged` by name |
| (part of the `resets` checks) | `post_synth_reset_synchronised` | partly | Design Assistant's reset rules R101 to R105, on the stand-in |
| (latch, gated-clock and loop rules of `drc_clean`) | `post_synth_structure_rules_clean` | partly | Design Assistant's rules C101, C102, A101, A103, A104, A107 and A108, on the stand-in |
| `post_synth_async_inputs_synchronised` (from the RTL, brief 500) | `post_synth_async_inputs_synchronised` | partly | the design's own netlist: an input pin with a false path must reach a register that feeds only one more register (or the asynchronous clears of a reset synchroniser) |
| (none: Vivado reads these attributes) | `post_synth_attributes_honoured` | n/a | `<top>.map.rpt` warning 10335 for `DONT_TOUCH`, `KEEP_HIERARCHY`, `fsm_safe_state` or `fsm_encoding` (see "Silent losses") |
| `post_synth_methodology_no_critical`, `post_synth_drc_clean`, `post_synth_exceptions_clean`, `post_synth_io_constraints_clean` | not judged | n/a | there is no methodology report; our exception and I/O checks read Vivado reports |
| `post_place_hold` | not judged | n/a | the fitter places and routes in one step; hold is judged after it |
| `setup` | `setup` | yes | `<top>.sta.summary` Setup and Recovery rows, every corner (slow 85 C, slow 0 C, fast 0 C): worst slack >= 0 and TNS 0 |
| `hold` | `hold` | yes | Hold and Removal rows, every corner |
| `pulse_width` | `pulse_width` | yes | Minimum Pulse Width rows, every corner |
| `no_unconstrained_endpoints` | `no_unconstrained_endpoints` | partly | `<top>.sta.rpt` Unconstrained Paths Summary (clocks, input and output ports and paths), every count 0. Vivado's version waives forwarded clocks and unloaded pins; this one has no waivers |
| (a missing clock is `no_clock` in check_timing) | `post_route_clocks_defined` | n/a | at least one user clock in the Clocks table, and none of the messages 332060 (a node acts as a clock with no clock assignment), 332142 (no user clocks: the analyser made default 1 GHz clocks), 332012 (no SDC read) |
| (UCIO-1 and NSTD-1 are part of `drc_clean`) | `pins_assigned` | n/a | `<top>.fit.rpt` messages 169085 and 169086 (a pin placed without a location), and the generator's `unassigned_ports` |
| (I/O standard and bank rules are part of `drc_clean`) | `io_rules_clean` | n/a | `<top>.fit.rpt` I/O Rules Summary: no failed rule. The I/O Assignment Warnings table (for example outputs with no drive strength assigned: the board file sets none yet) is recorded as the warning `io_assignment_incomplete`, not a gate |
| (the build fails when it does not fit) | `utilisation_within_device` | n/a | `<top>.fit.summary` Fitter Status Successful and every `used / available` row within the device |
| (none) | `constraints_honoured` | n/a | `<top>.sta.rpt` warnings 332049 and 332174: an SDC command or filter that was ignored |
| (`post_route_bus_skew_met` is Vivado's skew gate) | `skew_and_net_delay_met` | n/a | `report_max_skew` and `report_net_delay` after the fit, every operating condition: no negative slack; a `set_max_skew` or `set_net_delay` with no result fails |
| (none) | `delay_bounds_not_cut` | n/a | `report_exceptions`: a `set_max_delay` or `set_min_delay` that is fully overridden or invalid, or partly overridden while the SDC cuts registers or clocks; and warning 332182, a `set_max_skew` with no path left |
| (none; TIMING-6, TIMING-7 and TIMING-47 are methodology rules) | `clock_transfers_declared` | n/a | `report_clock_transfers` and each clock's source: clocks from different sources timed against each other, or clocks from one source cut with no synchroniser |
| (part of `cdc_no_critical`) | `crossings_have_synchronisers` | n/a | every register path between clocks of different sources must go straight to the first register of a chain that the design marked as a synchroniser, and that register may feed only the next one; or a simulation shows its data held ("Data held by an enable") |
| (an MTBF finding of `flow/cdc_margin.py`) | `synchroniser_mtbf_met` | n/a | `report_metastability`, every operating condition: each chain's worst-case figure against 1e9 years or the spec's `mtbf_requirement`. A chain with no figure makes the gate not judged, by name |
| (part of `exceptions_clean`) | `exceptions_effective` | n/a | `report_exceptions`: a false path or multicycle that matches no path or is fully overridden. A false path on a port alone is exempt |
| (part of `exceptions_clean` and `io_timing_clean`) | `timing_checks_clean` | n/a | `check_timing`, the items in `JUDGED_CHECKS`: multicycle setup and hold that do not pair, two clocks on one pin, I/O delays that are swapped or half given |
| `drc_clean` | not judged | n/a | Design Assistant's structure rules are a gate of their own after synthesis (above); critical warnings and pins have their own gates |
| (critical warnings are judged per report) | `no_critical_warnings` | n/a | no Critical Warning line in the map, fit, sta or asm report |
| `methodology_no_critical` | not judged | n/a | no report_methodology counterpart |
| `cdc_no_critical` | not judged | n/a | no report_cdc counterpart in Quartus Standard/Lite. `crossings_have_synchronisers` answers its main question only (see "Clock domain crossings on the device's own netlist") |
| `post_route_qor_assessment` | not judged | n/a | no report_qor_assessment counterpart |
| `power_junction_ok` | not judged | n/a | the Power Analyzer (`quartus_pow`) is not run |
| `exceptions_clean`, `io_timing_clean` | not judged | n/a | our checks read Vivado reports |
| `post_synth_clock_mux_clean`, `clock_mux_clean` (brief 514) | not judged | n/a | our clock-multiplexer check reads a dump of Vivado's netlist |
| `post_synth_serial_reads_in_time`, `post_synth_pins_driven_cleanly`, `serial_reads_in_time` (brief 515) | not judged | n/a | `flow/pin_checks.py` runs with `flow/run_vivado.sh` only |
| (write_bitstream failing stops the flow) | `assembler_ok` | n/a | `<top>.asm.rpt` Assembler Status is Successful. Every Error line of the reports is in gates.json `errors`, so a flow that stopped early (the timing analyser runs after the assembler) names its cause |
| `bitstream_present` | `bitstream_present` | yes | `<top>.sof` present and non-empty; SHA-256 recorded |

The table is `MAPPING` in `flow/quartus/gates.py`; a test fails if a Vivado post-route gate is missing from it.

### Silent losses (brief 368)

Quartus can drop something the SDC or the RTL asked for and still report a clean build. After the fit, `steps.sh` runs
`flow/quartus/constraint_checks.tcl` in the timing analyser, and four gates read the result. A missing report, or a `constraint_checks.txt`
without its `END` line, fails them.

| What is lost | Gate | What the message asks for | Who repairs it |
|---|---|---|---|
| An SDC command or filter naming something that does not exist | `constraints_honoured` | correct the name in `design.sdc`, or remove the command | constraints stage |
| A skew or net delay bound that the route violates (the timing summary does not show these) | `skew_and_net_delay_met` | relax the bound or shorten the path | constraints stage (it may send the RTL back) |
| A delay or skew bound removed by a false path or clock group on the same crossing | `delay_bounds_not_cut` | delete the cut or the bound | constraints stage |
| An attribute that asks for preservation or a safe state machine, under AMD's name | `post_synth_attributes_honoured` | use `preserve`, `keep` or `syn_encoding = "safe"` | RTL stage |

Design Assistant's rules A102 (a register that drives its own control signal) and A105 (a pulse generator) are now judged, in
`post_synth_structure_rules_clean`. A106 is recorded only: what its definition describes is a gate fed back to itself, which already
fails as a combinational loop (A101).

Recorded and not judged, with the reason:

* **Power-up levels**: a level dropped against an asynchronous clear is already a Critical Warning (18010), which `no_critical_warnings` fails. A RAM
  read register with an initial 1, as seeded here, kept both the level and the memory block, so no rule was written for it.
* **Attributes that are hints** (`ram_style` and others) and `ASYNC_REG` are recorded as warnings.

### Clock domain crossings on the device's own netlist (brief 458)

`constraint_checks.tcl` also lists every register-to-register path between two clocks after the fit (`crossings.txt`), cut or timed, with what the
end node feeds and what feeds it. `flow/quartus/crossings.py` reads that list beside `report_metastability`, `report_clock_transfers`,
`report_exceptions` and `check_timing`. A report that is missing, empty or cut off fails every gate that reads it.

| Fault | Gate | Who repairs it |
|---|---|---|
| A crossing that does not end at a marked synchroniser of two registers: none is there, logic stands between its stages, or nobody marked it | `crossings_have_synchronisers` | RTL stage |
| A first stage that feeds more than the second stage, or logic before the first stage that joins two signals which can change at any moment (an input pin counts) | `crossings_have_synchronisers` | RTL stage |
| A chain whose MTBF is below the limit | `synchroniser_mtbf_met` | RTL stage |
| Two unrelated clocks timed against each other, or two related clocks cut and not synchronised | `clock_transfers_declared` | constraints stage |
| A false path or multicycle that changes nothing | `exceptions_effective` | constraints stage |
| A multicycle pair that does not match, swapped or half-given I/O delays, two clocks on one pin | `timing_checks_clean` | constraints stage |

A design marks its own synchronisers in the RTL, on every register of the chain and on nothing else:

```systemverilog
(* altera_attribute = "-name SYNCHRONIZER_IDENTIFICATION FORCED_IF_ASYNCHRONOUS" *) logic meta;
```

**Only the mark makes a synchroniser (brief 471).** `report_metastability` also lists chains by itself: every register that is fed from another clock and feeds one more
register. The bits of a bus can look like that. So the gate reads, in each chain's own section, how it was found ("User Specified" or "Automatic") and how many registers it has:

| What the report says of the register where the crossing ends | The gate |
|---|---|
| marked, two registers or more | the crossing is synchronised, if nothing else is wrong with it |
| listed and not marked, one bit | **fails**, with the advice to mark both registers |
| listed and not marked, one bit of a value or one bit alone, taken on a synchronised control | goes to the simulation of held data, as any other value ("Data held by an enable") |
| listed and not marked, a value of several bits with no such control | **fails**, once for the value. The message says not to mark its bits: bits that are synchronised one by one arrive in different clock cycles |
| the section does not say how the chain was found, or how long it is | not judged, by name; never a pass |

`clock_transfers_declared` uses the same rule for related clocks that are cut. A Gray-coded value is synchronised bit by bit, so both of its registers carry the mark.
**A binary value whose registers are all marked passes this gate**: the netlist does not show how a value is coded. Mark a value of several bits only when one bit changes at a
time, or when its bits are separate signals that are never read together.

**The limit** is the one the Vivado flow uses: 1e9 years, or the spec's `mtbf_requirement`. Quartus prints no figure above "Greater than 1 Billion", so a
longer requirement is reported as not judged. The two tools do not assume the same input activity, so equal limits are not equal evidence.

Not judged, by name in `gates.json` `not_judged`:

* **A chain with no figure** ("Not Calculated"): one the analyser found by itself and nobody marked, or one in a design that misses timing. Never a pass.
  The bits of a held value, or of a value that fails the crossing gate, are not named here: they need no mark.
* **A pin's synchroniser that is not identified**, for its MTBF only; `post_synth_async_inputs_synchronised` already judges that it exists.
* **A path to or from a pin that another clock times**, for example a virtual clock: it is I/O timing.
* **A delay bound the check cannot read** (`-through`, a variable) on clocks from different sources.
* **More paths than are listed** (a very wide crossing, or a destination with 64 sources or more).
* **Gray coding, and paths between bits that meet again** after separate synchronisers: nothing here looks at them. Vivado's report_cdc does.
* **A reset that crosses into an asynchronous clear**: only paths into a register's data are listed. Design Assistant's reset rules judge the RTL's structure.
* **The MTBF of a reset synchroniser for which the analyser lists no chain** (for example when the SDC times the reset pin by the same clock): named under
  "failure rate of a reset synchroniser", with the pin and the first register. That the synchroniser is there is judged by the input-pin gate.
* **`check_timing` items other than the six judged** are recorded with their counts. `virtual_clock` reports that there is none, and `no_output_delay`
  reports the unused direction of a bidirectional pin. A minimum delay equal to the maximum is recorded too: it is how the flow writes a slow pin.

### Data held by an enable (brief 460)

A value of several bits may cross with no synchroniser of its own when a synchronised signal says when to take it and the sender keeps it still until then. The routed netlist
shows such a path (one source register straight into a register that is no synchroniser, whose other inputs follow a synchronised signal) and not whether the value is still:
the paths of the seeded designs `f35` (held) and `f41` (the value changes on every clock of the sender) are the same. A simulation tells them apart. After the build,
`flow/quartus/held_data.py` runs the design's own `tests/test_*_rtl.py` once more in Icarus with a monitor on each such pair of registers and writes `held_data.json` beside
the reports; an agent run does this itself. `crossings_have_synchronisers` reads it:

| What the simulation showed | The gate |
|---|---|
| at least 4 loads of at least 2 different values, and at each the sending register had not changed within the last receiving clock period and did not change before the next receiving edge | passes; the list of what the run was not judged on says that a simulation shows the held data for the cases run, no more |
| one load that was not held | **fails**, to the RTL, with the register and the time |
| too few loads, one clock only, or two clocks whose periods are in a ratio of small whole numbers (20 ns and 20 ns, 40 ns or 30 ns) | **fails**, to the test author, with what the bench must run |
| a register or its clock has no name in the RTL, the design's tests fail, there is no evidence, or it is of other files | **fails** |

What this can surprise you with:

* A bench whose two clocks have the same period shows nothing, even when the board's two oscillators have the same nominal frequency. Use periods such as 20 ns and 13.7 ns.
* A load is seen when the receiving register changes. Loading the value that is already there is not seen. A return to its first value may be a clear, so it
  neither fails nor counts (a single bit counts it).
* The bench's simulation top must be the design's top module or one below it that holds both registers. A bench of a lower module shows the data held for what the bench drives,
  not for what the module above it does.
* The clock is read from the `always` block that assigns the register. A register kept inside VHDL has no monitor and fails.
* With no synchronised signal behind the path, no simulation is asked for: the crossing fails.

### The netlist decides (brief 460)

Design Assistant's rules D101 and D103 read the RTL's structure on a stand-in family, and also name crossings of right designs. So a finding of theirs is a question, and
the routed netlist of the design's own device answers it (`structure.settle`). Each register a finding names is looked up in `crossings.txt`:

| What the netlist gates made of the register's paths | `post_synth_cdc_synchronised` |
|---|---|
| after synthesis only, or the fitter did not finish: no routed netlist | not judged: "open until the design is routed", with the registers named |
| every path is timed between clocks of one source, ends at a right synchroniser, or carries data that a simulation showed held | passes; the finding is kept in the record as not counted |
| a path fails `crossings_have_synchronisers` or `clock_transfers_declared` | not judged, naming the gate that fails; the build fails there, and that gate's message goes to the role that mends it |
| no path is listed for the register, or one that no gate judged | **fails**, naming the register |
| `crossings.txt`, `metastability.rpt` or `clock_transfers.rpt` is missing, empty or cut off | **fails**, naming the report; no role is asked to mend it, the build is made again |
| the register's clock launches more crossings than are listed | **fails**, naming the clocks |
| the rule counts more crossings than it names | **fails**; the stand-in project raises the tool's limits on names so that this does not happen for a wide value |

What this can surprise you with:

* A missing synchroniser is now reported after the fit and no longer after synthesis, so a wrong crossing costs one fit more.
* A failure of this gate is written in the routed stage as well as in the synthesis stage, because it becomes known there.
* A crossing list is cut short when one register is reached by 64 or more registers of another clock, or a pair of clocks has 20000 paths. A design with so wide a
  path between two related clocks fails here although nothing in it is wrong.
* D101 and D103 look at data only. A register that crosses into an asynchronous clear is judged by the reset rules R101 to R105, which stay failures after synthesis.
* The names are compared as they stand. A register that the device's own synthesis renamed or moved into a memory block has no answer and fails.

### Clock domain crossings, resets and structure: what is checked and on what (brief 352)

Design Assistant (`quartus_drc`) does not support MAX 10. The flow maps the same sources and the same `design.sdc` to a stand-in family and
runs Design Assistant there (`build/base/design_assistant/`, `flow/quartus/structure.py`). So its findings are about the RTL's structure; they say
nothing about this device's netlist, placement or metastability figures. The rules that count as failures and those that are only recorded are
`JUDGED` and `ADVISORY` in that file. Two limits a user could be caught by:

* Design Assistant does not report an input pin that is used without a synchroniser, because no second clock is involved. The input-pin gate
  covers that on the real netlist (`flow/quartus/async_inputs.tcl`), for the ports the SDC marks as asynchronous.
* Rule R102 (an external reset with no synchroniser) asks what the input-pin gate answers on the real netlist. When that shows a synchroniser on
  every asynchronous input, R102 is recorded and not a failure.
* The input-pin gate follows an input to registers. An input that goes straight to a memory block's port is not reported.

The tests are seeded faults in synthetic form: a missing synchroniser, a raw reset pin, a gated clock (`flow/tests/test_352_quartus_structure.py`).

## How the agent works on this board (brief 352)

| Stage | On this board |
|---|---|
| Constraints (3) | `board_constraints` writes `design.sdc`: the board clock, `derive_clock_uncertainty`, and false paths on the asynchronous inputs and slow outputs the board file names. An `.xdc` listed or lying in the design is an error (rule FDA-SDC-1). Code: `agent/core/constraints_sdc.py` |
| Roles' instructions | the constraints, clock domain crossing and stage 9 instructions, the tool descriptions and the knowledge skills are chosen by the board's vendor. A test assembles every role's request for this board and fails on AMD-only advice (`agent/tests/test_352_vendor_advice.py`) |
| Stages 4 to 8 | judged on the gates above. Every stage also needs `build_matches_design`: it fails when the design has an `.xdc`, an SDC command outside the allow-list or a wrong or missing board clock, or when the sources or constraints changed after the reports were made. A failed gate goes to its owner: pins, clocks and unconstrained paths to the constraints stage; synthesis errors, crossings, resets, structure and timing to the RTL. There is no separate placement stage: it is judged by the routed result |
| Stage 9 | one build. It stops for the owner's approval, bound to the SHA-256 of the `.sof`. An approved run loads that `.sof` into SRAM, checks the board over the UART and records it (see "On the board"). With no board, no adapter or a load that was not confirmed it stops with the reason, and asks for no repair of the design |
| `check` tool | the checks that read the sources only; it never starts Vivado here |

### What a run is not judged on

The run summary (`not_judged`, `debug_build: "not available"`) and the stage 9 page list by name every check a Vivado run is judged on and this one is not:
the gates marked "not judged" above, the standards rules that read a Vivado report (STD-CLK-03, STD-CDC-02, STD-METH-01), the synthesis report rules
(RPT-LL-02, RPT-CS-02, RPT-LOG-03), resource use against the architecture's prediction, the debug build, power and operating conditions on the board, and board bring-up while it has not passed. A stage passes on the
gates that exist; it is not evidence about the ones that do not.

## Proof designs and seeded faults (`flow/quartus/proof/`)

Each proof design keeps a Nexys A7 top unchanged and wraps it in a DE10-Lite top (`de10_*_top.sv`), clocked at 50 MHz with every
cycle-count parameter halved. The test shell's UART is on Arduino IO0 (FPGA receive) and IO1 (FPGA transmit). The Nexys's scanned
8-digit display is shown on HEX0..HEX5 by `common/de10_scan_to_hex.sv`, each digit lit 1/8 of the time (scan digits 6 and 7 are not shown).
Each design has a hand-written SDC: the 50 MHz clock, `derive_clock_uncertainty`, and zero I/O delays followed by false paths on the
asynchronous inputs and slow outputs, as the Vivado designs' XDC does.

| Design | From | Board I/O used | Port mapping the board forces |
|---|---|---|---|
| `de10_t1_dimmer_counter` | `designs/t1_dimmer_counter` | KEY, SW, LEDR, HEX0-5, Arduino IO0/1 | KEY1 up; SW9 down and SW8 clear (two keys only); SW7:0 the switch bank; LED9:0 |
| `de10_t1_gray_stepper` | benchmark dev task `t1_gray_stepper` | KEY, SW, LEDR | KEY1 the step button; SW9 the direction switch (the design reads SW15) |
| `de10_t1_pattern_sequencer` | benchmark dev task `t1_pattern_sequencer` | KEY, LEDR | KEY1 the button; LED9:0 |
| `de10_t1_elevator_fsm` | benchmark dev task `t1_elevator_fsm` | KEY, SW, LEDR | SW3:0 the call switches; LED9:0 |

The three tasks were picked from the benchmark's development split because their ports are buttons, switches and LEDs, which the
DE10-Lite has (the seven-segment display is exercised by `de10_t1_dimmer_counter`). `t1_bcd_updown` needs a third button; the T2 tasks
need I2C, SPI, QSPI, PDM or VGA peripherals the DE10-Lite does not have or the proof does not cover. Other tasks were tried; which, and
how they fared, is in the private record with the other Quartus results.

Seeded faults (each must fail the named gate): `faults/f1_unconstrained_clock` (a second board clock drives logic and has no
`create_clock`: `post_route_clocks_defined`), `faults/f2_impossible_period` (gray stepper with a 1 ns clock: `setup`),
`faults/f3_unassigned_pin` (gray stepper with an extra output `DEBUG_OUT` the board does not have: `pins_assigned`).
Brief 368's faults are `faults/f4` to `f19`: each passed the gates that existed before it except `f8`, `f9`, `f13` and `f17`, which were
already caught. `f14` (RAM read register) and `f19` (a bound refined by a tighter one, not a fault) must pass. `f7` (marked and unmarked synchronisers) passed until brief 471
and must now fail `crossings_have_synchronisers` for its unmarked one; the Gray bus of `f19` got its marks then. `flow/tests/test_368_quartus_silent_loss.py` lists the expected gate of each.
Brief 458's are `faults/f20` to `f39`, faults and their harmless twins; `flow/tests/test_458_quartus_crossings.py` lists the expected gate of each.
D101 names `f25` (clocks of one PLL, timed) and `f35` (data held behind a synchronised enable), which are right designs: the first passes, and the second
passes once the simulation of its bench has shown the data held. Of the two gates on crossings, `crossings_have_synchronisers` alone fails the seeded faults `f20`, `f34` and `f36` to `f39`; `f39` also fails the reset rule R104.
Brief 460's are `faults/f40` to `f44` (`flow/tests/test_460_quartus_settle.py`, `flow/tests/test_460_held_data.py`): an enable that is not synchronised, data that changes under a synchronised enable, a
register that crosses twice, a right design with a wide held value, and data that changes just before it has been taken. `f35`, `f41`, `f43` and `f44` have a two-clock bench
for `held_data.py`.

Brief 471's are `faults/f45` to `f47` (`flow/tests/test_471_marked_chains.py`): a bare bus in two rows of registers, a one-bit synchroniser without marks (`f23` is the same
with them), and a right handshake whose value the analyser lists as chains; it has a two-clock bench.

`de10_all_pins` makes every board pin a port so that the fitter's pin report gives each pin's bank; it is not a proof design.

`flow/tests/test_351_quartus_gates.py::test_real_builds_meet_their_expectation` checks the local builds of all seven when they exist
(skipped elsewhere).

## Lint and the plan's analysis proofs

- Verilator's `SYNCASYNCNET` tracks a whole bus as one net, so a reset synchroniser on `KEY[0]` beside an ordinary synchroniser on `KEY[1]` was reported although no
  bit is used both ways. On a board Quartus builds, a finding on a top-level input bus is judged per bit: Verilator reads a copy of the top with the bus split into
  one port per bit (`flow/lint_vector.py`), and the rule is off for the real sources only when that copy has no such finding. A bus used other than bit by bit, or a
  bit used both ways, still fails.
- An `analysis` proof in `verif/testplan.yaml` must name a gate from the table above. V1 refuses any other name on these boards, because the requirement could never
  pass at stage 9.

## On the board

```
python3 flow/bringup.py designs/<name> --board de10_lite --approved-sha256 <SHA-256 of build/base/<top>.sof> [--identity-only]
```

In an agent run stage 9 gives the command the hash of the owner's approval. `flow/quartus/bringup.py` runs these steps and stops at the first that fails:

| Step | Passes when |
|---|---|
| `build_ok` | the build's gates pass; its sources and constraints are the ones on disk; it carries a `BUILD_STAMP`; the `.sof` is an SRAM image for this device and has the approved SHA-256; the RTL's `DESIGN_ID` is the spec's |
| `discover` | the board lock is free; `jtagconfig` lists one cable, the recorded one, with one device, whose JTAG ID is the board file's; the named serial adapter is present and is not another board's |
| `program_base` | `quartus_pgm` loaded a private copy of the checked file, and its output says so line by line: the cable, the file and its checksum, the JTAG ID, one device configured, no errors. Exit code 0 without those lines is a failure |
| `identity` | over the UART: `DESIGN_ID`, `BUILD_STAMP`, and four patterns through the scratch register |
| `uart_tests` | the design's `tests/test_*_hw.py`. `--identity-only` leaves this out, for a design that has none, and the record says so |
| `still_alive` | after two seconds: the same identity, the scratch value kept, no UART errors counted |

An agent run goes back to its design only when the record says `design_fault`: its tests fail while the board still answers as this design, or its build lacks a build stamp or a readable design ID. Anything
else stops the run with its reason, because no change of RTL is known to cure it; a design that hangs its own shell looks the same as a loose wire and stops too. Every load and refusal is a line in `hw_audit.jsonl` in the log directory. `flow/quartus/program_sof.py` is
the one place that starts the programmer; it accepts no `.pof`, `.jic` or `.rpd`, under any name, and has no flash, erase, key or fuse option.

If the bring-up process is killed, `_handoff/board.lock` stays, with its process number in the text: check that the process is gone, then remove that lock.

### Local set-up

The board is named in `~/.config/fpga_design_agent/boards.yaml` (never committed). Neither value is searched for:

```yaml
boards:
  de10_lite:
    cable: "USB-Blaster [1-5]"        # as jtagconfig prints it; the numbers are the USB socket, so they change when the board moves to another one
    uart: /dev/serial/by-id/usb-...   # the USB-UART adapter, by its stable name
```

The USB-Blaster needs a udev rule on Linux. The vendor's own note (`quartus/drivers/linux_drivers_install_instruction.txt`) gives a file `/etc/udev/rules.d/92-usbblaster.rules` with one line for each cable type; the first
USB-Blaster is USB ID 09fb:6001.

### The UART adapter

The board has no USB-UART. The test shell's UART is on the Arduino header at 115200 baud, 3.3 V. Three wires, with a 1 kOhm resistor in series in each of the two signal wires, and never the adapter's supply pin:

| Signal | DE10-Lite | In series | Raspberry Pi Debug Probe, "U" cable | Raspberry Pi Pico with the `debugprobe_on_pico` firmware |
|---|---|---|---|---|
| host to FPGA | Arduino IO0 (pin AB5, marked RXD) | 1 kOhm | orange (TX, output from the probe) | GP4 (UART1 TX) |
| FPGA to host | Arduino IO1 (pin AB6, marked TXD) | 1 kOhm | yellow (RX, input to the probe) | GP5 (UART1 RX) |
| ground | Arduino GND | nothing | black | GND |

Sources: DE10-Lite manual v1.7 pages 32 and 33 (Figure 3-19, Table 3-8); Raspberry Pi's Debug Probe documentation and product brief (nominal I/O 3.3 V); *Getting started with Raspberry Pi Pico*, Appendix A
(PDF pages 18 and 19); Pico datasheet (I/O fixed at 3.3 V, PDF page 4).

Order: wire with both USB cables out, ground first; then the board's USB (Power Good on); then the adapter's USB. To disconnect: the adapter's USB, the board's USB, the wires, ground last. The adapter's TX idles high, so this order
reduces driving a part that has no supply, and the resistors limit what remains to about 3.3 mA. Both are our own precautions, not the manual's; the cases that remain are in the board file's `order_note`.

**Never 5 V logic.** The Arduino pins go straight to the FPGA. The MAX 10 datasheet's highest recommended input is 3.6 V (Table 8) and its absolute maximum is 4.12 V (Table 4), so a 5 V adapter exceeds the absolute maximum and can damage the
pin for good. Check that an adapter with a voltage jumper is on 3.3 V before it is connected. The supply rule, with page numbers, is the `supply` block of `boards/de10_lite/board.yaml`.

### What the board can prove

`BUILD_STAMP` is a hash of the sources and constraints. It shows which design was built, not which file was loaded: two builds of the same sources have the same stamp. `BUILD_ID` (register 0x05) is AMD's `USR_ACCESS` word and reads 0
here. The exact file is tied down only at the moment of loading, by the SHA-256 check and by the checksum the programmer prints, which must be the one stored in the `.sof`. The smallest way to close the gap, with no change to
the register map, is to read the device's JTAG USERCODE after loading: Quartus sets it to that same checksum by default. That is proposed, not built.

## What is not covered

- A result from a board: the path in "On the board" has been run against fakes only.
- On the board: any reading of temperature or voltage, any capture from inside the FPGA, and any proof of the exact file after it is loaded (see "What the board can prove").
- Debug: no Signal Tap variant.
- Constraints: a `set_max_delay` removed by a more specific `set_max_delay` is not reported.
- Attributes: only the four names above are judged.
- CDC: Quartus has no report_cdc counterpart here; what the crossing gates do not answer is listed under "Clock domain crossings on the device's own netlist".
- The power analyser, the methodology and QoR checks (see the gate table).
- Cyclone IV/V families, VHDL tops, non-ANSI or parameterised port lists, IP generation, a build cache.
- The board's VGA, SDRAM, accelerometer and ADC pins (not in `pins.yaml` yet).
- The board catalogue's `built` label reads Vivado smoke records only, so the DE10-Lite stays `documented`.

Sources: Terasic DE10-Lite User Manual v1.7 (2022-10), cited per pin group in `boards/de10_lite/pins.yaml`; Quartus Prime Lite 25.1std
(build 1129).
