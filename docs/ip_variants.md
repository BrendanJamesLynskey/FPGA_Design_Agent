# IP library variants: one block, several implementations

Some blocks can be built several ways: a filter can use many multipliers for speed, or one multiplier for size. This
page describes how the library stores those implementations ("variants") with the same ports and the same bit-exact
result, and what each one costs in logic, memory, multipliers, speed and latency. The costs are measured on an Artix-7
(xc7a100t) with Vivado 2026.1; no other device family has been measured, and nothing here has run on a board.

**Try it** (plain Python, no Vivado needed):

```
python3 -m flow.ipvariants fir --params TAPS=32,FOLD=8 --budget dsp=0 --objective fabric   # rank the FIR's variants
python3 -m flow.ipvariants --search fir filter                                            # find library entries (every word must match)
python -m agent ip search "low-pass filter"                                               # find by meaning; says 'nothing fits' (docs/ip_lookup.md)
python3 -m flow.ipvariants                                                                # check every entry
```

The planning stage reads these costs to pick a variant, and the timing-repair loop may swap one variant for another.
`flow/ipvariants.py` reads the data; `flow/ipchar.py` measures it. Code outside the library reads variants only through
`flow/ipvariants.py`, so the file formats below can grow without breaking its callers.

**Words used here**

- **Variant**: one implementation of a library entry, chosen by a string parameter (`IMPL`).
- **MAC**: multiply-accumulate, the core operation of a filter; a DSP slice does one per clock.
- **DSP slice**: a hard multiplier-adder block in the FPGA. **Block RAM tile**: a 36 Kb hard memory (half a tile is 18 Kb).
- **LUT RAM**: small memories built from the lookup tables (LUTs) of general logic.
- **II (initiation interval)**: clocks between accepted inputs; 1 means a new input every clock.
- **Latency**: clocks from an accepted input to its result.
- **Out of context (OOC)**: the block is built alone, without the rest of a design or any pin or I/O constraints.
- **WNS (worst negative slack)**: the worst timing margin against the target clock; below zero means the target was missed.
- **Fmax estimate**: 1000 / (period - WNS) from one routed run, in MHz.
- **Vectorless power**: power estimated with default switching rates instead of simulated activity; good for ranking only.
- **Characterisation**: measuring every variant at a few fixed parameter points.
- **Direct versus transposed form** (FIR): the direct form stores the last samples and multiplies each by its
  coefficient; the transposed form multiplies each new sample by every coefficient and stores running partial sums.
  The library's parallel FIR is direct form, because a transposed form mixes old and new coefficients for TAPS - 1
  outputs after a coefficient reload.

## 1. `ip.yaml`: what an entry declares

Three keys sit beside the existing ones (`parameters`, `latency`, `sweep_tested` and the rest):

```yaml
variant_param: IMPL               # the parameter that selects a variant (a string parameter of the top module)
variants:
  dsp_bram:                       # one key per variant; the names are the values of variant_param
    summary: one line, what the variant is
    when: one line, when to pick it
    uses:                         # predicted resources, expressions over the parameters (optional per key)
      dsp: ceil(TAPS / FOLD)
      bram_tiles: 0.5 * (ceil(ceil(TAPS / FOLD) * DATA_W / 36) + ceil(ceil(TAPS / FOLD) * COEF_W / 36))
    latency: FOLD + 8 + clog2(ceil(TAPS / FOLD))      # clocks, an expression; must equal the RTL's own figure
    ii: FOLD + 3                  # initiation interval in clocks (1 = a new input every clock)
    requires:                     # optional: expressions that must hold for this variant (its RTL guard refuses the rest)
    - FOLD >= 2 and FOLD <= TAPS
    params: {}                    # optional: parameters the variant fixes (none in the first three entries)
constraints:                      # expressions that must hold for every variant
- DATA_W + COEF_W + clog2(TAPS) <= 48
sweep_tested:                     # simulated points; variant_param may list several variants
- {IMPL: [dsp_bram, dist_ram, serial, lut_mult], TAPS: 16, DATA_W: 16, COEF_W: 16, FOLD: 4}
characterisation:
  part: xc7a100tcsg324-1          # one file per part: char/<part>.json
  clock_ns: 4.0                   # the target clock of the out-of-context runs
  points:                         # parameter points to measure; every variant is measured at every point
  - {TAPS: 16, DATA_W: 16, COEF_W: 16, FOLD: 4}
```

Rules, checked by `python3 -m flow.ipvariants` and by `python3 flow/net/ipdoc.py --check` (CI):

- `variant_param` is a declared parameter with `type: string`, its `set` equals the variant names, and its default
  is a variant. The RTL top has the same parameter with the same default (ipdoc compares them).
- Every variant has `summary`, `when`, `uses`, `latency` and `ii`. `uses` keys are among `lut`, `ff`, `lutram`,
  `bram_tiles`, `dsp`.
- Expressions use the entry's numeric parameters, `+ - * / // %`, `ceil`, `floor`, `min`, `max`, `clog2`, `log2`,
  `pow2` (2 to the power 0..64; there is no `**` operator, so an expression cannot build a huge number),
  comparisons, `and`/`or`/`not` and `a if c else b`. They are parsed, never executed as code. They must evaluate at the defaults, at every
  `sweep_tested` point and at every characterisation point.
- Every variant has its own RTL branch (its name appears as a string literal in the entry's RTL, which is also what
  the RTL's own guard accepts), runs in at least one `sweep_tested` point, and, unless it is the default, is named in
  a test file listed in `evidence.tests`. A variant declared without RTL or without a test fails the check.
- `characterisation` exists and its file `char/<part>.json` holds an `ok` row for every variant at every point, made
  with Vivado 2026.1. A row's latency and II equal the ip.yaml expressions at that point, and its DSP slices and block
  RAM tiles equal the variant's declared `uses` (so a planned DSP built in LUTs, or an adder pulled into a DSP slice,
  fails the check).
- Malformed input (a variant that is not a mapping, an expression that does not parse) is reported as a problem, not
  as a traceback.
- Known limit: the RTL and test ties are text matches. A variant whose name appears only in an RTL comment and a test
  comment would pass them; a stronger check would read the test module's variant list or the `IMPL ==` comparisons.
  Review catches the deliberate case; the check catches the honest mistake of declaring a variant and building nothing.
- **Latency is part of the contract only as a declared number.** A variant may have its own latency, but the RTL then
  exposes it (the `fir` top has `LATENCY` and `II` localparams; `dds_awg` and `adc_histogram` keep the same latency in
  every variant) and the tests measure it. A caller reads it and never assumes it.

Selection in RTL: one parameter (`IMPL`) with generate blocks when one top can hold all variants (all three entries
so far). Separate RTL files per variant behind a common wrapper are allowed too; `fir` keeps the folded core
(`fir_fold.sv`, three variants) and the parallel core (`fir_parallel.sv`) in their own files under one wrapper.
`IMPL` is an untyped string parameter (`parameter IMPL = "dsp_bram"`): Icarus Verilog 12 mis-sizes a typed `parameter
string` when it is overridden (an internal assertion), and the untyped form behaves the same in Vivado.

Variants steer synthesis by inference attributes (`use_dsp`, `ram_style`, `rom_style`) and by structure (a registered
read for block RAM, two RAM copies for a third port), never by instantiating a primitive, and never with an IP-catalog
core.

## 2. `char/<part>.json`: what the runner measures

`python3 -m flow.ipchar <block> [<block> ...]` runs every variant at every point in one Vivado batch session
(`flow/ipchar.tcl`): `synth_design -mode out_of_context`, `opt_design`, `place_design`, `route_design`, with a clock of
`clock_ns` on port `clk` and, since brief 283, the block boundary timed (an input and an output delay of a quarter of the
period on every other port, against a virtual clock that carries the block's clock insertion: briefs 274 and 276,
`FDA_OOC_IO_DELAY_FRAC`, `FDA_OOC_IO_REF`, [docs/ooc_clock_source.md](ooc_clock_source.md)). Each point takes a few minutes and up to about 6 GB of memory, so run
characterisations one at a time. The files are for the Artix-7 (xc7a100t-1) and, for some entries, the Kria K26 (xck26-2LV; since brief 289 the flow models a BUFGCE there, and all K26 rows (20 base rows and the 10 registered-variant rows of brief 286) were re-measured with it in [results/292_k26_remeasure](../results/292_k26_remeasure/README.md); each row keeps the figures measured with no clock-buffer model (insertion about 0.04 ns) in `before_clock_source`, as brief 283's rows keep theirs in `before_boundary`) and the Zynq-7000 (xc7z020-1).

```json
{
 "schema": "ipchar/1",
 "block": "fir", "version": "0.1.0", "part": "xc7a100tcsg324-1", "clock_ns": 4.0,
 "tool": "Vivado 2026.1 (build ...)", "date": "2026-11-12",
 "flow": "how the numbers were made, in words",
 "results": [
  {"variant": "dsp_bram", "params": {"TAPS": 16, "DATA_W": 16, "COEF_W": 16, "FOLD": 4},
   "status": "ok",
   "lut": 0, "ff": 0, "lutram": 0, "srl": 0, "bram_tiles": 0.0, "ramb36": 0, "ramb18": 0, "dsp": 0,
   "wns_ns": 0.0, "fmax_mhz": 0.0,
   "power_w": {"total": 0.0, "dynamic": 0.0, "static": 0.0, "confidence": "Low"},
   "latency": 0, "ii": 0}
 ]
}
```

- `params` is the full point without `variant_param` (defaults filled in).
- `status` is `ok`, `not run`, or `error: <first line>`; only `ok` rows carry numbers.
- `bram_tiles` counts 36 Kb tiles (a RAMB18 is 0.5), as the utilisation report does.
- `fmax_mhz = 1000 / (clock_ns - wns_ns)` after routing: an estimate from one run at the target clock, not a closure at
  that frequency. A design far below the target is under-optimised at the target; one far above it was not pushed.
  Negative WNS means the target clock was missed; the figure is then the speed the same run would reach.
  `fmax_setup_mhz` is that raw figure. `fmax_mhz` is the lowest of it, the 2 x WPWS pulse-width rule and, since brief 201,
  the clock-buffer limit of the part (`flow/fmax_cap.py`: Artix-7 and Zynq-7000 -1 464.0 MHz, K26 -2LV 725.2 MHz; an
  out-of-context run has no BUFG, a real design does). `fmax_bound` names the limit that binds and
  `fmax_clock_buffer_mhz` is the buffer limit; both appear only for a part with a recorded limit, and rows measured
  before brief 201 do not have them (none of them was above its limit).
- `power_w` is `report_power` without activity files (vectorless, default toggle rates). It ranks variants; it is not a
  board measurement. `static` is the whole device's static power and is the same for every row on a part.
- **Timed boundary (brief 283).** All 68 rows of the 18 files were re-measured with the boundary timed, so WNS and Fmax now include
  the paths from an input port and to an output port, under an assumed budget (a quarter of the period each way, not a measured
  parent). `worst_path_port` says whether the worst setup path starts at an input port, ends at an output port, both, or neither.
  `before_boundary` keeps the figures of the earlier run with the ports unconstrained (LUT, FF, WNS, Fmax and its date); the lookup
  (`flow/ipvariants.py`, `agent ip`) reads the row's own `wns_ns` and `fmax_mhz`, which are the timed ones. The file's `boundary`
  field records the delay fraction and the reference. The size of the change, and what part of it is placement and RTL drift
  rather than the boundary, are in [results/283_ipchar_timed_boundary](../results/283_ipchar_timed_boundary/README.md).
  Before that brief WNS covered register-to-register paths inside the block only; a block whose logic sits only between ports and
  output registers then had no Fmax (a dash), and with the boundary timed it has one.
- **Fmax with a timed boundary is an estimate with an assumed budget.** The delays scale with `clock_ns` (a quarter of the target period),
  so `1000 / (period - WNS)` on a path that starts or ends at a port is not the frequency at which that path closes if the parent's budget
  stays fixed in nanoseconds. A combinational path from an input port to an output port is held to half the period minus its delay.

## 3. `flow/ipvariants.py`: the read API for the planner

Plain Python and PyYAML; no Vivado and no simulator.

| Call | Returns |
|---|---|
| `entries_with_variants()` | entry names with a `variants:` block |
| `search(text)` | entries whose name, summary or variant summaries contain every word: the architecture stage searches the library before writing new RTL |
| `variants(block)` | the `variants:` mapping as written |
| `check_point(block, variant, params)` | why a point is outside the variant's space: unknown names, ranges, sets, `constraints`, the variant's `requires` (empty list: fine) |
| `predict(block, variant, params)` | `{"variant", "params", "latency", "ii", "uses": {...}}` at that point, from ip.yaml; ValueError outside the space |
| `measured(block, part=None)` | the rows of `char/<part>.json`, each with `part`, `clock_ns` and `tool` added |
| `variant_costs(block, params=None, part=None, clock_ns=None)` | one row per variant: `valid`, `predicted` (above), `measured` (the nearest characterised point, `exact: true` only at that very point), `cost` (predicted `uses`, overlaid with measured values only when exact) and, with `clock_ns`, `meets_clock` (None unless measured here) |
| `choose(block, params, part, budget, clock_ns, need_ii, objective)` | the `variant_costs` rows ranked, each with `fits` and `reasons` (outside the space, over budget, not known at this point, misses the clock, II too large); `note` on every row when the part has no measurements |

`budget` maps the `uses` keys (`lut`, `ff`, `lutram`, `bram_tiles`, `dsp`) to what the plan has left for this block.
`objective` orders the fitting rows: `area` (fewest DSP, then block RAM tiles, then LUTs), `fabric` (fewest LUTs, then
FFs), `throughput` (lowest II, then highest Fmax) or `fmax`. The planner applies its own rule: prefer a free
hard resource over fabric, so a plan that has DSP slices to spare passes them in `budget` and asks for `fabric`; a plan
that has spent them passes `dsp: 0` and the DSP variants drop out with a reason.

CLI, the same data as JSON:

```
python3 -m flow.ipvariants                                     # validate every entry with variants
python3 -m flow.ipvariants fir --params TAPS=32,FOLD=8 --clock-ns 5 --budget dsp=0 --objective fabric
python3 -m flow.ipvariants --search fir filter
```

Every check is made at the requested point. A budget key is checked against the ip.yaml prediction at that point
(DSP slices and block RAM tiles are declared for every variant), or against a measurement made at exactly that point;
a value known only from a nearby measured point is never used to pass a budget, and the row says the value is not
known there. The same holds for the clock: the Fmax estimate must have been measured at this point. The nearest
measured row is still returned in `measured`, for context. A planner that needs a point measured adds it to
`characterisation.points` and runs the characterisation. A point outside an entry's space (a parameter out of range, a
broken constraint, or a variant's own `requires`, such as `TAPS <= 64` for `lut_mult`) is never offered.

## 4. Adding a variant

1. Add the RTL behind the same top (`IMPL` value, generate branch or a new core file) and the `variants:` entry.
2. Run the entry's existing tests at the variant (add it to the tests' parameter points) and the differential test if
   the entry has one; add a seeded fault that only the new variant's code can catch.
3. Characterise: `python3 -m flow.ipchar <block> --only <variant>` (Vivado, minutes per point). Rows of other variants stay.
4. `python3 flow/net/ipdoc.py` regenerates the README's Variants table; bump the entry's version and CHANGELOG.

Entries with variants so far: [fir](../ip_lib/fir/README.md) (four), [dds_awg](../ip_lib/dds_awg/README.md) (two),
[adc_histogram](../ip_lib/adc_histogram/README.md) (two), [crc32_step](../ip_lib/crc32_step/README.md) (two; a CPU
function unit, docs/hwsw.md), and from brief 63D the buffer memories of
[eth_mac_rgmii](../ip_lib/eth_mac_rgmii/README.md) (`RX_RAM`), [icmp_echo](../ip_lib/icmp_echo/README.md) and
[ipv4_udp_tx](../ip_lib/ipv4_udp_tx/README.md) (`RAM`), two each (block RAM, LUT RAM).

Entries without variants can still be measured: `python3 -m flow.ipchar` writes their rows under the variant name
`base` (brief 63D: mdio_master, arp_responder, ipv4_udp_rx, igmp_join), and `flow/net/ipdoc.py` shows them in a Cost
section of the README. The runner also reads the RTL of the entries an entry depends on (`depends` in ip.yaml).

An entry whose logic sits only between its input ports and its output registers has no
register-to-register path out of context: its row records no WNS and no Fmax estimate. Inside a design its line in
the hierarchy report can be far above the out-of-context count, because synthesis merges the logic that drives it into
it (`crc32_step` `word`: 95 LUTs out of context, 283 in the BRV32P core's report, 97 there with its hierarchy kept;
the core grows by 371 (387 with the hierarchy kept): results/64a_hwsw/core_ooc.json). Measure such a block by the growth of the design
around it.

## 5. Registered-boundary variants (brief 286)

With the block boundary timed (brief 283) the worst path of some entries starts or ends at a port, so a user who connects the block
combinationally gets a lower Fmax than a user who registers around it. A **registered-boundary variant** is a named variant of an entry
(the `IMPL` value with the suffix `_reg`, or `reg_in` / `reg_cfg` where the entry had only one variant) with flip-flops at the ports that
carry the worst path. The existing variants and their rows are unchanged; the new rows sit in the same char file.

What each variant registers, in the entry's own `ip.yaml` and README:

| Entry | Variants | Registered | Latency added |
|---|---|---|---|
| `crc32_step` | `word_reg`, `byte_reg` | `in_valid`, `crc_in`, `data_in` | 1 clock |
| `arp_responder` | `reg_in` | the receive stream, the lookup request, `flush`, `own_mac`, `own_ip` (not `m_axis_tready`) | 1 clock on every input-to-output path |
| `mdio_master` | `reg_in` | `go`, `rd`, `phy`, `reg_a`, `wdata`, `mdio_i` (sampled at the same instant on the line) | 1 clock before busy rises |
| `fir` | `dsp_bram_reg`, `dist_ram_reg`, `serial_reg` | one holding register per input stream (not `m_ready`) | 1 clock |
| `dds_awg` | `bram_reg`, `lut_reg` | `tick`, `step`, `wave`, `amp_shift` | 1 clock |
| `igmp_join` | `reg_in` | the receive stream, own addresses, group table and enables (not `m_axis_tready`) | 1 clock |
| `ipv4_udp_rx` | `reg_cfg` | `own_ip`, `ports`, `port_en` (the stream is a handshake and is left alone) | configuration takes effect 1 clock later |

Rules every registered variant follows:

- **A port that belongs to a handshake is never registered by a plain flip-flop.** A ready input (`m_axis_tready`, `m_ready`) feeds the block's
  own state in the same clock; registering it would let a beat be taken or lost. Such a port is left unregistered and named in the entry's
  documentation. A valid/data input with a ready output gets a holding register whose ready comes from registers only (`fir`).
- **Behaviour that a user could guess wrong is written down.** `fir`: the base variants never accept a sample while `c_valid` is high; the
  registered ones cannot make `s_ready` depend on `c_valid`, so no sample is accepted once `c_valid` has been high for a clock, and a sample offered
  in the same clock as `c_valid` rises is accepted in that clock and applied after the first coefficient beat, in acceptance order. The first
  gap between two accepted samples is 2 clocks (the register takes one sample ahead of the core); the steady spacing is the declared II.
  `mdio_master`: a frame starts one clock after `go`. `igmp_join`: a join, leave or query verdict is seen one clock later.
- **The cost is one flip-flop per registered input bit plus the latency**, both measured and in the entry's variants table.
- **The lookup chooses by the measured row.** `agent ip` / `ipvariants.choose` with a clock returns a registered variant only when its own row at that
  point reaches the clock; where registering did not help (the next-worst path is the reset port, or an internal path) it is not recommended.
  The size of each gain, and where it did not help, is in [results/286_registered_boundary](../results/286_registered_boundary/README.md).
- Rows of a registered variant have no `before_boundary`: they were never measured with the ports unconstrained.
- **What the board showed (brief 296, Nexys A7-100T, one die at 31 C).** Two pairs were swept upward in clock until their results went wrong. `igmp_join` `reg_in` failed 4.3 % higher than `base` (350.0 against 335.714 MHz, 3 loads each), the size the tool's Fmax for the two builds gave (+4.1 %), where the char rows show no change; `arp_responder` `reg_in` failed at the same clock as `base` (428.571 MHz, 3 loads each), where the char rows show +23.8 % and the tool's Fmax for the two builds showed 4.3 % less. The gain in the char row comes from the quarter-period charge on a port; in a harness whose generator sits on the same die and does not make that path the worst, it did not appear. A registered variant's gain is therefore a statement about the boundary it was timed with, not about the block alone ([results/296_nexys_registered_margin](../results/296_nexys_registered_margin/README.md)). A repeat with three placements per variant of `igmp_join` (brief 297) gave first failures of 325.0 to 341.667 MHz for `base` and 330.0 to 350.0 MHz for `reg_in`, overlapping ranges, so the 4.3 % is inside the 5 to 6 % that placements of one variant spread by and is not shown to belong to the variant ([results/297_regpair_placement_spread](../results/297_regpair_placement_spread/README.md)). Six placements per variant (brief 299: brief 297's three rebuilt and reproduced exactly, and three drawn by the new `place_directive` setting) spread the base's first failure over 325.0 to 355.556 MHz and the registered variant's over 325.0 to 350.0 MHz, with medians of 341.667 and 335.833 MHz (a ratio of 0.983; exact Mann-Whitney p = 0.43), so the 4.3 % is one value a placement can give and no gain is seen beyond placement ([results/299_regpair_more_placements](../results/299_regpair_more_placements/README.md)) Brief 301 asked whether counting failures at fixed clocks would see a 2 to 4 % effect through that spread: from the twelve builds' own spread (3.12 %), ten placements per variant give a power of 0.62 to 0.76 at a true 4 % difference and 0.20 to 0.24 at 2 % for every way of reading the threshold, so the board step was not run ([results/301_fixed_clock_failure_count](../results/301_fixed_clock_failure_count/README.md)). Brief 304 put the boundary on a real pad (one Pmod pin, a pattern path with a register at each side): packing the two registers into the pad's logic moved the first failure from 123.3 to 223.8 MHz (ratio 1.815, the tool's loop figure 1.899), and a faster pad to 387.5 MHz, so a port that crosses a real pad is costed by its pad buffers (1.51 ns in, 3.0 to 4.3 ns out) and route, which the quarter-period charge does not include; one pin, one die, the pattern path stands in for a block ([results/304_boundary_real_pin](../results/304_boundary_real_pin/README.md)).

## 6. Pad-facing ports (brief 306, opt-in)

The block-alone char run gives every port a quarter of the clock period (sections 2 and 5). That is the right kind of charge for a port that meets another block's
register inside the chip. A port that goes through a real pad is different: the buffer delay is fixed in nanoseconds and depends on the output's drive and slew, and
packing the register into the pad's input/output logic (`IOB TRUE`) removes the route between register and buffer. Brief 304 measured both on the Nexys A7-100T (slow corner:
input buffer 1.510 ns, output buffer 4.283 ns at drive 4 with slow slew and 3.033 ns at drive 12 with fast slew, route 1.530 ns on the output side and 4.243 ns on the input
side when the register was not packed). `flow/pad_charge.py` holds those figures (`flow/data/pad_charge_7series.json`, every entry naming its report) and the loop figure
built from them; brief 306 tested them on three more pads ([results](../results/306_pad_charge/README.md)).

**How to mark a pad-facing port.** In the entry's `characterisation` block list the ports, one string per port (a bus name stands for all its bits):

```yaml
characterisation:
  pad_ports:                      # optional; absent means every port keeps the period fraction (the default)
  - "dout=out:LVCMOS33:12:FAST:packed"       # <port>=<in|out>:<iostandard>:<drive|->:<slew|->:<packed|unpacked>[:<bank>]
  - "din=in:LVCMOS33:-:-:packed"
```

or set `FDA_OOC_PAD_PORTS` to the same strings separated by commas (`none` turns the list off; the variable wins over the file). The runner then issues `set_input_delay` or
`set_output_delay` of the table's absolute delay for those ports (pad delay, plus the fabric route when the setting says `unpacked`) and leaves every other port on the period
fraction. What a user could guess wrong:

- **Off by default.** Without `pad_ports` the constraints and the jobs file are exactly those of briefs 274 and 276 (tested); no existing char file changes.
- **It needs the boundary timed** (`FDA_OOC_IO_DELAY_FRAC` above 0, the default); with the boundary off the runner refuses a pad port rather than ignore it.
- **The charge is the buffer and the route only.** The register's own clock-to-output or setup stays in the block's path, and an external device's own timing (its output delay, its
  trace) is not in the table. The pad in 304 had no connector or load.
- **Only measured settings are in the table; nothing is guessed.** Output, LVCMOS33, packed, bank 15: drive 4 and 12 at slow and fast slew (all four pairs), plus drive 4 slow unpacked; input: the
  buffer (which did not depend on drive or slew), packed and unpacked; bank 35: drive 12 fast and its input buffer. A setting that is not there (another drive, another standard, another part)
  raises an error. Brief 306 tested the guess that only the slew moves the output delay and it was wrong: at the slow corner drive 12 took 0.72 ns off the output buffer at slow slew and 0.70 ns at
  fast slew, slew took 0.55 and 0.53 ns off.
- **A port's bank** can be given as a sixth field (`...:packed:35`); it defaults to 15, where most of the table was measured. The one bank-35 pin measured had both buffers 0.05 ns faster.
- **`packed` is the user's statement**, not checked against a netlist here: say `packed` only when the register at that port is placed in the pad's input/output logic.
