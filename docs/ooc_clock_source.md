# Out-of-context runs model the clock buffer (brief 271) and the block boundary (brief 274)

Status: default for the agent's out-of-context flows on Artix-7 and Zynq-7000 parts. The before and after figures are in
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
7-series device has BUFGCTRL X0Y0 to X0Y31). For any other part there is no value, and the run keeps no buffer, as before: the site was not measured there.

## Switching it off, and what it does not do

- `FDA_OOC_CLK_SRC=none` turns the property off (the earlier behaviour, for a before and after comparison); `FDA_OOC_CLK_SRC=<site>` uses another site.
- Characterisation rows made before this change were measured without the buffer; they are not re-run here and are not comparable on paths between a gated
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
  lower than rows measured before brief 274 (those had no timed boundary). Characterisation rows made earlier are not re-run here.
- **What it does not do.** It does not know the parent's real clock arrival or placement: the skew it exposes is the one the modelled global buffer produces.
- Measured fixtures and numbers: [results/274_ooc_boundary_delays](../results/274_ooc_boundary_delays/README.md).
