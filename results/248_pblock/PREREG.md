# Brief 248 pre-registration: does a pblock on the latency-critical path help?

Written 2026-11-30 09:36 (clock time, `date`; committed 09:37), before any arm was placed and routed. Committed before the first run. Vivado 2026.1, part
xck26-sfvc784-2LV-c (the KR260's K26), one thread, one place-and-route at a time.

## Question

Does a pblock around the fast-path cells shorten the fast path's data-path delay, and make it less variable, compared with the placer's free
placement? Brief 216's closure recipe `pblock` never fired in a real run, so its value is unmeasured.

## Designs (as committed, built out of context)

All three are placed and routed out of context at the committed clock **6.2061 ns** (161.1328125 MHz, the 10G core's user clock), the clock of
`results/b110/ooc` and `results/b119/ooc`. The block is wrapped with registered inputs, as those results do. Placement is never started from a
board's pin constraints, so the region's location is arbitrary (below).

| Design | Out-of-context top | Fast-path cells (pblock members) | Start event | End event |
|---|---|---|---|---|
| `designs/b96_kr260_10g` | `tools/pblock248/b96_fast_wrap.sv`: `rx_path_legacy`, the go-pulse and event crossings, the order bus, `tx_path`, exactly as `b96_core.sv` (default RATE_MATCH = 0) instantiates them | `u_rx/*`, the six crossing instances `u_p_*`, `u_bus/*`, `u_tx/*` (everything but the wrapper's boundary registers) | the register that captures the GT word holding the price | the transmit word register inside `tx_path` that drives the GT (order start block) |
| `designs/b110_itch_ouch` | the committed `ooc_wrap` + `itch_ouch_top` (N_INST 4) | `u_dut/u_mold/*`, `u_dut/u_dec/*`, `u_dut/u_book/*`, `u_dut/u_risk/*`, `u_dut/u_ouch/*` (M2's path: last byte of the triggering message to the order's first word) | the registered payload stream entering `mold_rx` | the order frame's first word in `ouch_enter` |
| `designs/b119_tcp_fast` | the committed `ooc_wrap` + `tcp_fast` (with its `ouch_enter`) | `u_dut/*` (go presented to the segment's last byte) | the registered `go` entering `tcp_fast` | the segment byte register at the output |

Cell sets come from these latency-path definitions (the stage file `latency_stages.yaml` for b96, `docs` M2 for b110, M1-M3 for b119), not from
any timing report. The b96 design is the receive-to-transmit chain without the GT, the host registers and the PS: the full board build needs the GT
Wizard and board pins and is the subject of other briefs; this is a stated limit, not a swap. If a design cannot be synthesised as committed it is
dropped and the report says so; no other design is substituted after results are seen.

## Arms

- **A**: no pblock.
- **B**: one pblock (`fast_path`) holding the fast-path cells, region sized by the recipe's own fit rule (`closure_recipes._pre_pblock`: region LUTs
  at least 1.3 x the cells' LUTs; the LUTs are the synthesis hierarchical report's Total LUTs of those blocks). Region: SLICE columns X23 to X40
  (18 columns, the xck26's second clock-region column), rows from Y60 up, as many rows as the rule needs. Flip-flop capacity (16 per slice) is also
  checked and reported.
- **C**: the same columns and start row at 1.5 x B's slice count.

The plans are built through `apply_recipe` (the recipe's own pre-check accepts them) and the Tcl is `render_impl_tcl` unchanged: `create_pblock`,
`resize_pblock -add`, `add_cells_to_pblock`, then `opt_design`, `place_design`, `route_design`. No `phys_opt_design`, so the netlist is the same in
every arm.

## Seeds

Five placement settings, identical for every arm and design: `place_design -directive` in {Default (no directive), Explore, ExtraTimingOpt,
WLDrivenBlockPlacement, AltSpreadLogic_medium}. `opt_design` and `route_design` use their defaults. The runs of one design start from the same
post-synthesis checkpoint. 3 designs x 3 arms x 5 = at most 45 runs, order: design by design (b119, b96, b110), within a design seed by seed over
the arms, so an interrupted matrix still has every arm at each finished seed.

## Metrics (per run, from files in `results/248_pblock/`)

1. **Primary: fast-path data-path delay (ns)**: the "Data Path Delay" of the worst setup path from a sequential fast-path cell to a sequential
   fast-path cell (`report_timing -from $fp -to $fp -delay_type max -max_paths 1`, where `$fp` is the fast-path cells that are sequential).
   Paths between two cells of the set may cross the b96's clock-domain crossing; those paths are in the set and are not special-cased.
2. Secondary: the mean data-path delay of the 50 worst endpoints of the same set (`-max_paths 50 -nworst 1`).
3. WNS (ns) at the committed clock (`report_timing_summary`), and an Fmax estimate `1000 / (6.2061 - WNS)` MHz, labelled as WNS-derived (it is a
   linear extrapolation of the worst path of one run, not a closed-clock measurement).
4. Latency in clocks: unchanged by construction (same post-synthesis netlist, no `phys_opt_design`, no register added). Checked, not assumed: the
   flip-flop count of the placed design must equal arm A's for the same seed; a difference is reported as a netlist change.
5. Run time (s, the batch session from `open_checkpoint` to the last report) and the spread (range, max minus min) over the 5 seeds.
6. A pblock check per B and C run: the number of cells Vivado reports as members, against the number of cells the patterns matched in synthesis.

## Decision rule (fixed now)

For each design, arm B **helps** when both hold:
- the median over the 5 seeds of the primary metric is at least 5 % lower than arm A's median: (median_A - median_B) / median_A >= 0.05;
- the spread does not widen: range_B <= range_A.

A pblock **helps** overall only if arm B helps on at least two of the three designs. Arm C does not enter the decision; it shows how sensitive B is
to the region's size. A run that fails (the pblock cannot be placed or routed) counts against B on that design, with the error stated. Designs
dropped for a reason stated before their runs do not count towards the "two of three"; a result on fewer than three designs is stated as such.
Ties and the secondary metrics never override the rule. A "null" is reported first.

## Stop rules

Weekly usage (`_handoff/usage_check.sh`, shared with another lane): no new runs at 30 %, all work stops at 40 % with `BLOCKED:`. If time or usage
runs short, all arms of fewer designs are finished rather than fewer arms of all designs. Heavy slot 2 under prefix `248:`, Vivado under
`systemd-run --user --scope -p MemoryMax=...`.

## What this cannot show

- Out-of-context runs have no pin or GT-placement pull, so the region's location is arbitrary; a real design's pblock sits near the pins and
  transceiver that fix its ends. The result is about compactness of the fast-path cells, not about where they sit on the device.
- The designs close at the committed clock with slack in most runs; the placer does less work when the target is met, so a gain may be small for
  that reason. A tighter clock is not part of this pre-registration.
- Placement variety is the placer's directives, five settings; it is not a random-seed sample.
