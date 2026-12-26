# Design standards (v1.9)

Versioned: **v1.9** (2026-12-22, brief 356: STD-SHELL-01, a parameter of the test shell used by the design). v1.8 (2026-12-18, brief 330: STD-CLK-05 reads the architecture clock domain's `gt_refclk: true` (or `false`) before its name-and-frequency guess); v1.7 (2026-12-18, brief 329: STD-CLK-05 a top-level port on a transceiver reference-clock pin enters through the IBUFDS_GTE* buffer, never a plain IBUFDS or IBUF; and STD-CLK-01 accepts IBUFDS_GTE2/3/4/5 as clock sources, outputs O and ODIV2); v1.6 (2026-12-03, brief 271: STD-CLK-04 a module output port driven by a register on a gated clock (advisory)); v1.5 (2026-11-30, brief 252: STD-CDC-03 a configuration value that crosses into the design takes effect at a defined point (advisory), STD-CDC-04 the closest spacing of pulses across a pulse crossing); v1.4 (2026-11-27, brief 246: STD-COMB-01 `always @(*)`, STD-STUB-01 primitive-named stubs, STD-RST-01 skips simulation stubs and honours a recorded emphatic async-reset waiver, STD-RST-02 board async reset boundary); v1.2 (2026-11-24, brief 208: a clock mux declared in `architecture.yaml` `clock_muxes` passes STD-CLK-01); v1.1 (2026-11-24, brief 205: initial values became the setting `rtl.initial_values`); v1.0 was 2026-11-02, brief 05d. The agent's RTL, and anything a human adds, follows these rules; the
flow checks the ones a program can check (`flow/standards_check.py`) and lists the rest for the human reviewer.
The rules come from the owner's plan, from the knowledge bank (the `reset-strategy`, `clock-domain-crossing` and
`clocking` skills: "clock enables, not gated clocks"; reset policy per the bank) and from the practice in Adam
Taylor's FPGA Horizons issue 5 article ("What Star Trek can teach us about using AI in FPGA design": keep it
synchronous, declare the clock domains, standard interfaces, and treat the AI as a junior engineer held to the same
gates as human RTL). A change to a rule bumps the version above and the checker's `VERSION`.

## The standards

1. **Synchronous design only.** No derived or gated clocks (use a clock enable on the declared clock), no latches, no
   combinational loops. The one exception is a clock mux that a clock enable or a data mux cannot replace (brief
   208): a BUFGMUX_CTRL, or a BUFGCTRL switched on S, declared in `architecture.yaml` as
   `clock_muxes: [{instance, primitive, inputs: [domain, ...], output: domain, condition, reason}]`. `condition` is
   the reason a clock switch is acceptable: `static` (fixed after configuration), `test_only`, `reset_on_switch` or
   `tolerant` (Altera's four conditions). Constrain it with generated clocks on the mux output
   (`flow/clock_mux_check.py`, KB `amd-clock-mux-constraints`).
2. **Every clock domain is declared** in `architecture.yaml` (`clock_domains`), which the owner approves before RTL
   is written, and every crossing goes through a named CDC primitive from the bank, listed under `crossings`.
3. **Reset is synchronous** unless the spec says otherwise or the module is a declared reset synchroniser
   (`reset.synchronisers`); the bank's reset-strategy skill is the policy.
4. **New block interfaces are AXI4-Lite or AXI4-Stream** with AMBA port names (`<prefix>_awvalid`, `<prefix>_tdata` ...).
5. **Initial values follow the setting `rtl.initial_values`** (default `allow`; see [Initial values](#initial-values-rtlinitial_values)). ROM initialisation with `$readmemh` / `$readmemb` passes in every mode.
6. **A waiver is a comment on the line (or the line above): `// std-waive: STD-XXX-NN <reason>`.** A waiver without a
   reason is itself a failure.

## Rule table

`rtl` rules run when RTL is written (stage 2 gate `standards_rtl`); `post_synth` rules run on the Vivado reports of the
synthesised design (stage 4 gate `standards_post_synth`). A checkable rule that could not run (tool or report missing)
counts as a failure, not a pass.

| Rule | Stage | Rule text | How it is checked |
|---|---|---|---|
| `STD-ARCH-00` | rtl | architecture.yaml exists and has the shape the checker reads | flow/architecture.py check_architecture |
| `STD-CLK-01` | rtl | no derived or gated clocks: every clock a register uses is a clock input, an alias of one, or the output of a clock-network primitive (MMCM, PLL, BUFG, a transceiver reference-clock buffer IBUFDS_GTE2/3/4/5, or a declared clock mux) | static scan: edge signals of every always block against ports, assigns and instance outputs; clock-gating primitives (BUFGCE, BUFGMUX, BUFHCE) refused; a BUFGMUX_CTRL, or a BUFGCTRL with both clock inputs connected, refused unless `architecture.yaml` `clock_muxes` declares the instance (brief 208) |
| `STD-CLK-05` | rtl | a top-level port on a transceiver reference-clock pin (MGTREFCLK*) of the board enters the design through the IBUFDS_GTE* buffer of the family (IBUFDS_GTE2 on 7 series, IBUFDS_GTE3 on UltraScale, IBUFDS_GTE4 on UltraScale+ and Zynq UltraScale+, IBUFDS_GTE5 on Versal), never a plain IBUFDS or IBUF; a standards finding on the clock source is not answered by swapping the buffer (brief 329). **Brief 330:** the Architect declares which port is a reference clock with `gt_refclk: true` on that port's `clock_domains` entry (`false` for a port that only looks like one); the declaration is used before the name-and-frequency guess, and a pin on an MGTREFCLK pin in the XDC is still taken as it is. The `O` and `ODIV2` outputs of the GT buffer are clock sources for STD-CLK-01 (`ODIV2` normally goes to a BUFG_GT). | board pin data (`flow/gt_parts`, `boards/<board>/board.yaml` `gt` refclk) against the design's XDC pins; with no XDC yet, the clock domain's `gt_refclk` field; failing that, the architecture clock domain at the board's reference-clock frequency on a port named like a reference clock; the buffer found by following the port through the RTL (`rule_gt_refclk`) |
| `STD-CLK-04` | rtl | advisory (a warning, never a failure): a module output port is driven by a register on the free-running clock, not on a gated clock (a BUFGCE or BUFGCTRL output, a gate cell, or a clock made in logic). A gated clock lags the free-running clock behind its global buffer by about 2 ns in a real design, so a path from a register on it into the parent's clock domain loses that time (brief 271: a block that passed alone missed 50 MHz inside its engine). Fix: drive the port from a flip-flop on the free-running clock, no logic between the flip-flop and the port, a clock enable allowed | static scan: the nets that carry a gated clock in a module, the registers they clock (through child modules) and the output ports those registers reach; `// std-waive: STD-CLK-04 <reason>` |
| `STD-CLK-02` | rtl | every clock of the top module is declared in architecture.yaml clock_domains | static scan against architecture.yaml |
| `STD-CLK-03` | post_synth | every clock source in the synthesised design's clock network is a declared domain | clock-net scan of report_clock_networks (clock_networks_synth.rpt) against architecture.yaml |
| `STD-RST-01` | rtl | synchronous reset: a reset is not in a sensitivity list (the bank's reset-strategy skill: follow the spec; FPGA default synchronous), except in a declared reset synchroniser | static scan of sensitivity lists; architecture.yaml reset.synchronisers, a `// std-waive` comment, or (brief 246) the user's recorded emphatic confirmation: spec.yaml `reset.async_waivers` (`registers`, `confirmation`: the user's words verbatim, containing "confirm ... asynchronous reset") waives it for the named registers |
| `STD-RST-02` | rtl | a reset input that arrives asynchronously from the board (spec.yaml `reset.asynchronous_input: true`) is taken by a reset synchroniser (asynchronous assert, synchronous de-assert: `xpm_cdc_async_rst`, or a module in architecture.yaml `reset.synchronisers`) at the top boundary and reaches no register or other instance directly (brief 246, owner 2026-11-27) | static scan of the top module's reset port uses and instances |
| `STD-COMB-01` | rtl | a combinational block is `always_comb` (or an `assign`), never `always @(*)` or `always @*`: the implicit sensitivity list does not run at time 0 when no input changes, which left a signal at X in simulation (brief 235). The design's own `rtl/*.sv\|*.v` only; library, vendor and shell code is not scanned; simulation stubs (`rtl/*sim_stubs*.sv`) and `ifndef SYNTHESIS` regions are skipped | static scan; `// std-waive: STD-COMB-01 <reason>` |
| `STD-STUB-01` | rtl | advisory (a warning, never a failure): a module named like a Xilinx primitive or XPM macro is defined only inside `ifndef SYNTHESIS`; the house convention is `rtl/xilinx_sim_stubs.sv` (brief 246) | static scan of module names against the primitive list |
| `STD-SHELL-01` | rtl | a parameter of the test shell sets the shell only. `TIMEOUT_CYCLES` is how long the shell's serial link waits for the next byte; a design that takes it as a limit of its own changes when a bench shortens it, so that is a failure (brief 356). A limit gets a parameter of its own. A warning, not a failure, for the shell's other parameters, and when the request or a customer's answer asks for the use (a sentence that names this parameter and no other of the shell's) | static scan of the module that instantiates `fpga_shell` ([flow/shell_params.py](../flow/shell_params.py)); names that are passed on whole and plain `localparam` aliases are followed. A VHDL design is read after GHDL has replaced the generics by values, so nothing is found there |
| `STD-LATCH-01` | rtl | no latches | Verilator -Wall LATCH warnings; Yosys proc (a $dlatch cell) |
| `STD-LOOP-01` | rtl | no combinational loops | Verilator UNOPTFLAT warnings; Yosys check (logic loop) |
| `STD-INIT-01` | rtl | initial values in synthesisable RTL follow the setting rtl.initial_values (allow, the default: power-up values pass, an initial block that does more is flagged; warn: reported, not failed; deny: no initial blocks or register initial values); ROM initialisation ($readmemh/$readmemb) passes in every mode | static scan; // synthesis translate_off regions are skipped |
| `STD-INIT-02` | rtl | a register never has both a reset and a different initial value; with the reset model reset (the default) control state (an FSM, a valid flag) keeps its reset, with the model reprogram (every reset reconfigures the FPGA) control state has an initial value or a reset | static scan of declarations and clocked blocks; // std-waive: STD-INIT-02 <reason> |
| `STD-CDC-01` | rtl | every clock-domain crossing is a named CDC primitive from the bank, listed in architecture.yaml crossings, and instantiated; no module mixes two clocks outside one | architecture.yaml crossings against the instances in the RTL; static scan of clocks per module |
| `STD-CDC-03` | rtl | advisory (a warning, never a failure): a multi-bit configuration value that crosses into the design (a handshake or array synchroniser whose signal is a configuration, limit, threshold, setting, parameter or control value) states in architecture.yaml `applied: {mode: commit \| frame_boundary \| static \| immediate, ...}` when it takes effect, and for a commit or frame boundary the RTL loads the working register from the staged value only under the qualifier signal; the check sees the declared structure, not that the qualifier is a real frame boundary | architecture.yaml crossings against the RTL (flow/config_apply.py; docs/cdc_config_apply.md) |
| `STD-CDC-04` | rtl | a pulse crossing (xpm_cdc_pulse or a toggle synchroniser) states the closest spacing of its source pulses (`min_spacing_ns`, `min_spacing_src_cycles`, or the spec's `pulse_spacing` answer) and the spacing is at least the pulse width plus twice the larger clock period (AMD UG974 v2026.1); an unknown spacing or a shorter one fails (a counter or FIFO crossing has no limit); a pulse crossing with no spacing stated, or one under 3 destination cycles, is a warning | architecture.yaml crossings and clock_domains, spec.yaml pulse_spacing (flow/pulse_spacing.py) |
| `STD-CDC-02` | post_synth | report_cdc on the synthesised netlist has no Critical row | Vivado report_cdc (cdc_synth.rpt), gate post_synth_cdc_no_critical |
| `STD-METH-01` | post_synth | report_methodology on the synthesised netlist has no Critical Warning | Vivado report_methodology, gate post_synth_methodology_no_critical |
| `STD-AXI-01` | rtl | a new block interface is AXI4-Lite or AXI4-Stream with AMBA port names (prefix_awvalid, prefix_tdata ...) and the right direction | architecture.yaml interfaces against the module's ports |
| `STD-AXI-02` | rtl | ports named like an AXI interface belong to a declared interface | port-name pattern scan |
| `STD-WAIVE-01` | rtl | every waiver states a reason | static scan of std-waive comments |
| `STD-REV-01` | review only | a multi-bit crossing uses Gray code, a handshake or an asynchronous FIFO, never a bit-by-bit synchroniser | review only: the data type of a crossing is not in the netlist |
| `STD-REV-02` | review only | AXI protocol semantics: valid is not withdrawn before ready, no combinational ready-to-valid loop | review only (a formal property is the way to check it) |
| `STD-REV-03` | review only | reset values and enables follow the spec and the bank's reset-strategy skill | review only |

Tools: Verilator `--cc --Wall` warnings `LATCH` and `UNOPTFLAT`, Yosys `proc` and `check`, a SystemVerilog scanner in
the checker (comments removed; modules, ports, `always` sensitivity lists, assigns, instances), and the Vivado
`report_cdc`, `report_methodology` and `report_clock_networks` the build writes after synthesis.

## Initial values and resets (`rtl.reset_model`)

Owner decision (2026-11-26, brief 231), the middle ground between "never an initial value" and "initial values everywhere". Verilator's
`PROCASSINIT` (it fires on every register with an initial value that a clocked block also writes) is switched off in the agent's `lint`
tool and in `flow/lint_ruleset.py`; `STD-INIT-01` and `STD-INIT-02` replace it. The reasoning follows AMD's advice (UG949) that a defined
power-up state is good practice and the observation that a reset costs a control signal and routing for every register it reaches.

| The register | Reset model `reset` (default) | Reset model `reprogram` |
|---|---|---|
| a datapath register with an initial value and no reset | passes | passes |
| any register with a reset and a different initial value | `STD-INIT-02` fails (two start states: one at configuration, one at reset) | `STD-INIT-02` fails |
| a register with a reset and the same initial value | passes | passes |
| control state (an FSM state, a valid, busy, full, empty, pending, active, armed, running, done or flag bit) with an initial value and no reset | `STD-INIT-02` fails: a reset while the design runs cannot restore it | passes: the initial value is the reset value |
| control state with neither an initial value nor a reset | not this rule's business | `STD-INIT-02` fails |

`reprogram` is for a design in which every reset reconfigures (reprograms) the FPGA, so the configuration loads every initial value again
and no running reset exists. The owner's reason: initial values are particularly useful for such designs. Where it is set, strongest
first: the run (`--set rtl.reset_model=reprogram`), `architecture.yaml` (`rtl: {reset_model: reprogram}`), `spec.yaml` (`reset: {model:
reprogram}`), `flow/gates.yaml`, then `reset`. The interview asks for it when the spec has no reset input (a default of `reprogram` is
offered then) and, in other words, when the spec does not settle whether it has one ([how it is read](agent.md#how-specyaml-is-read-flowspec_readpy-brief-413)). Control state is recognised by name, a register declared on one line with several names (`logic a = 0, b = 1;`) is read
for its first name only, and a value that is not a literal (a parameter) is not compared; a waiver (`// std-waive: STD-INIT-02 <reason>`)
excuses a finding. `rtl.initial_values: deny` already flags every initial value, so `STD-INIT-02` stays silent then.

## Initial values (`rtl.initial_values`)

Owner decision 38 (2026-11-24, brief 205). AMD (UG949) and Altera both recommend defined power-up values, so the checker
no longer bans initial values by default. The setting has three values:

| Value | Initial block that only gives constant start values (`initial q = 1'b0;`, a `for` loop that fills a memory) or a register initial value (`logic q = 1'b0;`) | Initial block that does more | `$readmemh` / `$readmemb` ROM initialisation |
|---|---|---|---|
| `allow` (default) | passes | `STD-INIT-01` fails | passes |
| `warn` | reported as a warning, the check does not fail | reported as a warning | passes |
| `deny` | `STD-INIT-01` fails (the earlier behaviour for an initial block; a register initial value is also flagged) | `STD-INIT-01` fails | passes |

"More than power-up values" means a delay (`#10`), an event or level wait (`@`, `wait`), a loop other than `for`
(`forever`, `repeat`, `while`), `fork`, `if` or `case` sequencing, or a system task such as `$display`, `$finish` or
`$random`. Constant maths functions (`$clog2`, `$sin`, `$sqrt` ...) and `$readmem` are not "more".

Where it is set, strongest first:

1. the run: `python3 flow/standards_check.py designs/<name> --set rtl.initial_values=deny` (or `evaluate(..., settings={"rtl.initial_values": "deny"})`);
2. the design: `architecture.yaml`, `rtl: {initial_values: deny}` (checked by `STD-ARCH-00`);
3. the flow default: `rtl.initial_values` in `flow/gates.yaml` (the shipped value is `allow`).

The result file records the effective value and where it came from (`settings` and `notes.initial_values`). A waiver
(`// std-waive: STD-INIT-01 <reason>`) still excuses a finding in any mode.

**An initial value is a power-up state, not a reset.** The reset rules (`STD-RST-01`, the `HDL-RST-*` rules and the
reset-strategy skill) are unchanged. Where a design has a reset, the reset still defines the state: it is what returns the
design to a known state while it runs, and an initial value cannot. A register that must restart on a command, a fault or a
reset release needs the reset; a register that only needs a defined state at configuration (a valid flag, a counter, a table)
can use an initial value and save the reset's routing and control-set cost. Initial values are loaded when the device is
configured (7-series, UltraScale+ and Zynq PL registers and block RAM); they take effect again only on reconfiguration, and the
equivalence checks (`docs/oss_synth_eqy.md`) still compare the post-reset state, not INIT values.

## Limits of the static checks

The scanner reads one level of module hierarchy and plain-identifier aliases (`assign clk = CLK100MHZ;`); an expression
or a generate-built clock it cannot follow is reported as a derived clock, never passed. It checks that a crossing
names a primitive and that the primitive is instantiated, not that the primitive is the right one for the data
(STD-REV-01). AXI checks cover names, completeness and direction, not protocol behaviour (STD-REV-02).
