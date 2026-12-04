# Brief 276: block-alone boundary delays that carry the clock insertion

Plain headline: **yes. With the boundary delays measured from a virtual clock that carries the block's own clock insertion, the 1.6 ns pessimism on every output path is gone:
a re-registered output and a clock-enable-only output now show zero clock skew and about 1.6 ns more slack than in brief 274, and the gated output still loses 1.93 ns against them.**
One part, one clock, one placement per row, so differences of a few tens of ps are noise.

## Setup

- Vivado 2026.1, xc7a100tcsg324-1 (7-series), clock 10 ns, `HD.CLK_SRC BUFGCTRL_X0Y16` in every row, place and route, through the real `flow/ipchar.tcl`.
- Boundary delays: 25 % of the period (2.5 ns) on every port but `clk`. Two methods, both rerun in this session:
  - `on`: brief 274's method, delays relative to `clk` (`FDA_OOC_IO_REF=clk`).
  - `ins`: brief 276's method, the new default (`FDA_OOC_IO_REF=insertion`): a virtual clock `fda_io_ref` of the same period with `set_clock_latency -source` equal to the
    insertion delay Vivado puts on the block's own registers, read from the worst path launched by a register clocked straight from the port (`STARTPOINT_CLOCK_DELAY`), measured
    after synthesis, after placement and after routing.
- Fixtures (`flow/tests/fixtures/ooc_boundary/`, as in brief 274): (a) `gated_out` output register on a BUFGCE clock; (b) `gated_rereg` the same, output re-registered on `clk`;
  (c) `ce_only` clock enable only.
- Runner: `flow/tests/fixtures/ooc_boundary/measure.py build/276 10 on,ins`. Records: `records/fixtures_10ns.json`; reports (golden): `golden/`.

## Result

Worst path into an output port, setup, 10 ns clock (the `on` rows reproduce brief 274's numbers exactly):

| Fixture | 274 method (`on`): output slack | 274 method: skew | 276 method (`ins`): output slack | 276 method: skew | Change in slack |
|---|---|---|---|---|---|
| (a) output register on BUFGCE clock | +2.421 ns | -3.614 ns | **+4.058 ns** | **-1.988 ns** | +1.637 ns |
| (b) output re-registered on `clk` | +4.364 ns | -1.610 ns | **+5.984 ns** | **0.000 ns** | +1.620 ns |
| (c) clock enables only | +4.341 ns | -1.633 ns | **+5.984 ns** | **0.000 ns** | +1.643 ns |

- Insertion measured after placement and used: (a) 1.626 ns, (b) 1.626 ns then 1.610 ns after routing, (c) 1.633 ns. After synthesis Vivado estimates only 0.973 ns (no placement, no
  routing), so the value is re-measured after placement; the reports use the post-route value.
- The gate still costs what it cost: (a) loses 1.926 ns against (b) and 1.926 ns against (c) (brief 274: 1.94 and 1.92 ns). The skew left on (a), -1.988 ns, is the gate's own delay
  (the gated clock reaches the flip-flop 3.614 ns after the port, the free-running clock 1.626 ns).
- Zero skew shows in the report as the missing "Clock Path Skew" line; the records store 0.0.
- **Input side, read with care.** Input paths are timed against a slow-corner launch (1.61 ns) and a fast-corner capture clock (0.56 ns) at setup, so they now read 1.05 to 1.07 ns of
  negative skew, slack 5.92 to 5.97 ns for (b) and (c), against +7.55 to +7.58 ns with the 274 method (which had +0.56 ns of positive skew, optimistic). The input side is therefore
  conservative by about 1 ns; the output side, the one the gated clock hurts, is matched. The input paths of the three fixtures are not gated.
- Block WNS: `on` 2.421, 4.364, 4.341 ns; `ins` 4.058, 5.972, 5.924 ns (the input path is the worst for (b) and (c) with the new method).

## What changed in the flow

`flow/ooc_boundary.tcl` (new: `ooc_boundary`, `ooc_refine`, `ooc_insertion`), sourced by `flow/ipchar.tcl` and the `run.tcl` of `flow/arith_pareto.py`; `flow/ooc_clock_src.py`
(`io_reference()`, `FDA_OOC_IO_REF`: `insertion` default, `clk` for brief 274's behaviour, or a number of ns); `flow/ipchar.py` (`ipchar(io_ref)`, `ipchar(boundary_tcl)`);
`flow/ipchar.tcl` also writes `timing_worst_input.rpt`. Board tops (`flow/build.tcl`) are unchanged. Documentation: [docs/ooc_clock_source.md](../../docs/ooc_clock_source.md).
Tests: `flow/tests/test_271_ooc_clock_src.py`.

## Known gaps and limits

- One part, one clock (10 ns), one placement per row; the insertion changes a little with fanout and placement, so the value is measured per run, not fixed.
- A block with no register clocked straight from the clock port (everything behind a gate) has no insertion to measure: the latency is then 0 and the log says so (`none-found`).
- Input paths are conservative by about 1 ns (fast-corner capture clock), see above.
- Characterisation rows made before briefs 274 and 276 are not re-run.

## Records

- `records/fixtures_10ns.json`: the six runs (three fixtures, methods `on` and `ins`) with output and input path slack and skew, block WNS and the measured insertion.
- `golden/<fixture>_<on|ins>_worst_output.rpt`, `..._worst_input.rpt`, `..._timing_summary.rpt`: the Vivado 2026.1 reports the records are read from (`flow/tests/test_271_ooc_clock_src.py` checks the records against them).

## Reproduce

Take a heavy slot (`_handoff/take_heavy_slot.sh`), source `/opt/Xilinx/2026.1/Vivado/settings64.sh`, set `VIVADO` to that `vivado`, then
`systemd-run --user --scope -p MemoryMax=3G python3 flow/tests/fixtures/ooc_boundary/measure.py build/276 10 on,ins` (six runs, about 90 s each). `FDA_OOC_IO_REF=clk` restores brief 274's method.
