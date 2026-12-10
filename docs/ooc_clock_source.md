# Out-of-context runs model the clock buffer (brief 271) and the block boundary (brief 274)

Status: default for the agent's out-of-context flows on Artix-7 and Zynq-7000 parts (global buffer site `BUFGCTRL_X0Y16`) and, since brief 289, on the Kria K26 (`BUFGCE_X0Y24`). The before and after figures are in
[results/271_layer_norm_v22](../results/271_layer_norm_v22/README.md).

## What changed

An out-of-context run (a block built alone, `synth_design -mode out_of_context`) has no clock buffer: the clock port is an unbuffered net. In a real design
the free-running clock goes through a global buffer, and a clock gated by a BUFGCE sits behind that buffer, so the gated clock arrives about 2 ns later than
the clock that reaches the parent's own registers. A block-alone run could not see this: a path from a register on the gated clock into logic on the
free-running clock looked as if both clocks arrived together. Measured in brief 271: a LayerNorm block whose output registers were on the gated clock met
timing alone and missed 50 MHz inside its engine once the buffer was modelled.

AMD's method for a block that will sit inside a larger design is the `HD.CLK_SRC` property on the clock port (UG905), set after synthesis. The agent's
out-of-context flows now set it by default:

| Flow | Where |
|---|---|
| IP characterisation (`flow/ipchar.py`, `flow/ipchar.tcl`) | `set ipchar(clk_src)` in the jobs file, `set_property HD.CLK_SRC` on the job's clock port after `synth_design` |
| Arithmetic Pareto points (`flow/arith_pareto.py`) | `set clk_src` in the generated `run.tcl`, same property on port `clk` |

The value comes from `flow/ooc_clock_src.py`: `BUFGCTRL_X0Y16` for a 7-series or Zynq-7000 part (the site AMD's method and the brief 271 runs used; every
7-series device has BUFGCTRL X0Y0 to X0Y31). For the Kria K26 (UltraScale+, `xck26-...-2LV`) the value is `BUFGCE_X0Y24` (brief 289, see the last section). For any other part there is no value, and the run keeps no buffer, as before: the site was not measured there.

## Switching it off, and what it does not do

- `FDA_OOC_CLK_SRC=none` turns the property off (the earlier behaviour, for a before and after comparison); `FDA_OOC_CLK_SRC=<site>` uses another site.
- Characterisation rows made before this change were measured without the buffer; they were not re-run in that brief (brief 283 later re-ran them) and are not comparable on paths between a gated
  and a free-running clock. Paths inside one clock domain are unaffected.
- The property models one global buffer on the clock. It does not model clock-region placement, the buffer's real site or the rest of the design's clock tree.
- Build flows with a board top (`flow/build.tcl`) have a real clock buffer and are unchanged.

## The matching check

A design that drives a module output port from a register on a gated clock gets the advisory standards finding `STD-CLK-04` (rule HDL-CLK-05 in
[hdl_coding_standard.md](hdl_coding_standard.md), [design_standards.md](design_standards.md)); the fix is to re-register the port on the free-running clock.

## Boundary delays for block-alone runs (brief 274)

A block built alone leaves its ports without timing constraints, so a path from a register on a gated clock to an output port, the very path whose skew
broke the decoder engine, was never timed against `clk`. The clock buffer model of brief 271 is not enough by itself: it only matters for paths that are timed.

The flows now also put a boundary budget on every port but the clock, after synthesis:

| Setting | Default | Meaning |
|---|---|---|
| `FDA_OOC_IO_DELAY_FRAC` | `0.25` | `set_input_delay` and `set_output_delay` of this fraction of the clock period, relative to `clk` (`0` or `none`: off; must be below 1) |

- **Why a quarter.** The input delay stands for the time the parent's logic and routing spend before the port, the output delay for what the parent needs after it
  (routing, a little logic, setup). A quarter each way leaves the block three quarters of the period, which is a modest, round budget, not a measured one. A parent
  with deep logic around the block needs a larger fraction; set it per run. The value is a budget, not a guarantee about any particular parent.
- **Where.** `flow/ipchar.tcl` (jobs file value `ipchar(io_frac)`) and the generated `run.tcl` of `flow/arith_pareto.py` (`set io_frac`). Every input except the clock gets the
  input delay; every output gets the output delay. A refusal is logged, not fatal.
- **Not applied** to a board top (`flow/build.tcl` and the board flows): its ports are real pins with the board's own constraints.
- **Effect on other numbers.** Block-alone WNS and Fmax read from `timing_summary.rpt` now include the input-to-register and register-to-output paths, so they can be
  lower than rows measured before brief 274 (those had no timed boundary). The IP library's characterisation rows made earlier were re-run with the boundary timed in brief 283 ([results/283_ipchar_timed_boundary](../results/283_ipchar_timed_boundary/README.md)); the old figures stay in each row's `before_boundary` field.
- **What it does not do.** It does not know the parent's real clock arrival or placement: the skew it exposes is the one the modelled global buffer produces.
- Measured fixtures and numbers: [results/274_ooc_boundary_delays](../results/274_ooc_boundary_delays/README.md).

Brief 276 changes what the delays are measured from (next section); `FDA_OOC_IO_REF=clk` restores the behaviour described above.

## The boundary delays carry the clock insertion (brief 276)

Brief 274's delays were relative to `clk` itself. The port clock has no insertion delay, while every register in the block sees the modelled buffer (`HD.CLK_SRC`, about 1.6 ns
on 7-series), so every output path read about 1.6 ns pessimistic (skew -1.61 ns for an output on `clk`). A parent design's capturing flip-flop sees the same insertion, so the
boundary should be timed against a clock that arrives as late as the block's own.

| Setting | Default | Meaning |
|---|---|---|
| `FDA_OOC_IO_REF` | `insertion` | `insertion`: delays relative to a virtual clock `fda_io_ref` (same period) with `set_clock_latency -source` equal to the measured insertion; `clk`: brief 274's behaviour; a number: that many ns of source latency |

- **Method and why.** A virtual clock with a source latency states "the other end of this path is clocked this long after the clock source", which is what an off-block
  register behind the same buffer is; `set_clock_latency -source` is the documented tool for an off-block clock arrival (AMD UG903, the clock latency constraints). The out-of-context
  property and flow are in UG905. `set_output_delay -reference_pin` was not used: in a block-alone run there is no parent pin to refer to.
- **Where the number comes from.** `ooc_insertion` (in `flow/ooc_boundary.tcl`) reads `STARTPOINT_CLOCK_DELAY` of the worst path launched by a register whose clock pin is on the
  clock port's own net, register-to-register where one exists. A register behind a clock gate is deliberately excluded (it sees the gate's delay too, 3.6 ns on the fixtures against
  1.6 ns). The value is set after synthesis, re-measured after placement and again after routing (`ooc_boundary_refine:` lines in the log): before placement Vivado estimates 0.97 ns
  on the fixtures, against 1.61 to 1.63 ns once placed, because the estimate has no routing.
- **Block with no register on the port's net.** There is nothing to measure; the latency is 0 and the log says `none-found`. Give a number with `FDA_OOC_IO_REF=<ns>` then.
- **What it fixes and what it does not.** Output paths from registers on the free-running clock now show zero skew; the gated output keeps the gate's own delay as negative
  skew, which is the cost a parent would see. Input paths are timed against a slow-corner launch (insertion) and a fast-corner capture clock at setup, so they read about 1 ns
  conservative; the latency cannot remove that difference. The insertion is for one clock buffer, not the parent's real clock tree.
- **Where.** `flow/ooc_boundary.tcl` (sourced by `flow/ipchar.tcl` and the `run.tcl` of `flow/arith_pareto.py`, never by a board flow). `flow/ipchar.tcl` also writes
  `timing_worst_input.rpt`.
- Measured: [results/276_ooc_output_delay_insertion](../results/276_ooc_output_delay_insertion/README.md) (re-registered and CE-only outputs +5.984 ns, skew 0; gated output +4.058 ns,
  skew -1.988 ns; 274's rows +4.364, +4.341 and +2.421 ns).

## The K26 gets a clock buffer model (brief 289)

Before brief 289 the K26 had no entry in `SITES`, so a block-alone run on it set no `HD.CLK_SRC`, the clock stayed an unbuffered net and the insertion the boundary delays are referenced to read about 0.04 ns, against 1.8 ns on the Artix-7: the K26 boundary figures of brief 283 were timed against an almost zero-latency reference.

| Part | Property set by the flow | Insertion the boundary delays use |
|---|---|---|
| xc7a100t, xc7z020 | `BUFGCTRL_X0Y16` | about 1.8 ns (crc32_step) |
| Kria K26 (xck26-sfvc784-2LV-c) | `BUFGCE_X0Y24` | 1.0 to 2.4 ns over 12 rows (median 1.78), 2.23 ns on crc32_step |
| other UltraScale+ parts | none | as before (not measured) |

- **Site.** The K26 has `BUFGCE_X0Y0` to `X0Y95` (clock regions X1Y0 to X1Y3). `BUFGCE_X0Y24` is the lowest of four sites tried on crc32_step (2.23 ns, against 2.51, 2.74 and 3.01 for X0Y0, X0Y48, X0Y72) and sits in the middle clock region X1Y1. It is a model of one buffer, not the parent's real one; the choice moves the insertion by up to 0.8 ns on that block.
- **Placement dependence.** The tool times the route from the buffer site to where the block is placed, so the insertion changes with placement (1.0 to 2.4 ns on the K26 rows measured).
- **Switch.** `FDA_OOC_CLK_SRC=none` gives the earlier K26 behaviour; `FDA_OOC_CLK_SRC=<site>` uses another site.
- **Rows.** Brief 292 re-measured all 20 base K26 characterisation rows with the buffer (and, after brief 286's registered variants merged, their 10 K26 rows) and rewrote the char files: the IP lookup now reads the new K26 figures, and each row keeps the earlier ones (no buffer modelled) in `before_clock_source`. Over the 20 rows Fmax changed by -15.5 % to +5.7 % (median -4.35 %), the insertion read 1.0 to 2.4 ns (median 1.78). See [results/289_k26_clock_insertion](../results/289_k26_clock_insertion/README.md) for the cause and [results/292_k26_remeasure](../results/292_k26_remeasure/README.md) for the 20 rows and what was not measured.
