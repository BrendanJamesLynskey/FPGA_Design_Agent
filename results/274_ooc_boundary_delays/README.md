# Brief 274: block-alone out-of-context builds constrain the block boundary

Plain headline: **yes. A block-alone build now times the path from a register on a gated clock to an output port, and the gate shows up as a timing cost of
about 1.9 to 2.0 ns on that path.** Before, that path was not timed at all (slack `inf`, path group none) and the block's WNS (+7.24 ns) said nothing about it.
One part, one clock, one placement per row, so differences of a few tens of ps are noise.

## Setup

- Vivado 2026.1, xc7a100tcsg324-1 (7-series), clock 10 ns, `HD.CLK_SRC BUFGCTRL_X0Y16` (brief 271) in every row, place and route, through the real `flow/ipchar.tcl`.
- Boundary delays: `FDA_OOC_IO_DELAY_FRAC=0.25`, i.e. `set_input_delay` and `set_output_delay` of 2.5 ns relative to `clk` on every port but `clk`. "Off" is the same flow with
  `FDA_OOC_IO_DELAY_FRAC=0` (the behaviour before brief 274).
- Fixtures (`flow/tests/fixtures/ooc_boundary/`, own small designs: a registered 16-bit add, enable in, 16-bit output): (a) `gated_out` the output register is on a BUFGCE clock;
  (b) `gated_rereg` the same, and the output re-registered on `clk`; (c) `ce_only` a clock enable on the output flip-flops, no gating.
- Runner: `flow/tests/fixtures/ooc_boundary/measure.py build/274 10`. Records: `records/fixtures_10ns.json`; reports (golden): `golden/`.

## Result

Worst path into an output port, setup, 10 ns clock:

| Fixture | Off: output-path slack | Off: block WNS | On: output-path slack | On: clock skew on that path | On: block WNS |
|---|---|---|---|---|---|
| (a) output register on BUFGCE clock | not timed (`inf`) | +7.240 ns | **+2.421 ns** | **-3.614 ns** | +2.421 ns |
| (b) output re-registered on `clk` | not timed (`inf`) | +6.617 ns | +4.364 ns | -1.610 ns | +4.364 ns |
| (c) clock enables only | not timed (`inf`) | +7.227 ns | +4.341 ns | -1.633 ns | +4.341 ns |

- (a) loses 1.94 ns against (b) and 1.92 ns against (c) on the same output constraint. That is the expected result (about the global-buffer delay): the gated clock reaches the
  output register 3.614 ns after the port (1.892 ns to the first buffer by `HD.CLK_SRC`, 0.096 ns through the BUFGCE, 1.626 ns of routing to the flip-flop), against about 1.6 ns for a
  flip-flop on `clk` directly. (b) and (c) pay nothing for the gate, as expected.
- **Read the absolute slack with care.** The output delay is relative to the port clock, which carries no insertion delay, so every output path here shows 1.6 ns of negative skew,
  gated or not, and the absolute slack is pessimistic by about that much for any block. The cost of the gate is the difference between fixtures, not the skew figure alone. The budget
  fraction (25 %) is an assumption about the parent; it is not measured.
- With the delays off, WNS cannot reveal any of this: it is a register-to-register figure and the three fixtures differ only by 0.6 ns there (unrelated to the gate).
- At 10 ns every row meets timing. The gated output still costs 1.9 ns of slack; at a tighter clock it would turn into a failure. Not run here: one clock only.

## What changed in the flow

`flow/ooc_clock_src.py` (`io_fraction()`, `FDA_OOC_IO_DELAY_FRAC`, default 0.25), `flow/ipchar.tcl` and `flow/ipchar.py` (`ipchar(io_frac)`), `flow/arith_pareto.py` (`set io_frac`).
Board tops (`flow/build.tcl`) are unchanged. `flow/ipchar.tcl` also writes `timing_worst_output.rpt` (worst path into an output port). Documentation:
[docs/ooc_clock_source.md](../../docs/ooc_clock_source.md). Tests: `flow/tests/test_271_ooc_clock_src.py` (Tcl present for block-alone, absent for board tops, the setting honoured, golden reports match the records).

## Known gaps and limits

- One part, one clock (10 ns), one placement per row; no input-side gating fixture (the input delay is set, its paths are not examined here).
- Block-alone numbers measured before brief 274 (the characterisation rows) had no timed boundary; they are not re-run and a re-run can read lower.
- The property models one global buffer, not the parent's real clock tree.

## Records

- `records/fixtures_10ns.json`: the six runs (three fixtures, delays off and on), part, clock, fraction, clock source, with the worst output-path slack, its skew and the block WNS.
- `golden/<fixture>_<off|on>_worst_output.rpt` and `..._timing_summary.rpt`: the Vivado 2026.1 reports the records are read from (`flow/tests/test_271_ooc_clock_src.py` checks them against the records).

## Reproduce

Take a heavy slot (`_handoff/take_heavy_slot.sh`), source `/opt/Xilinx/2026.1/Vivado/settings64.sh`, set `VIVADO` to that `vivado`, then
`systemd-run --user --scope -p MemoryMax=3G python3 flow/tests/fixtures/ooc_boundary/measure.py build/274 10` (six runs, a few minutes each). Placement varies a little between runs.
