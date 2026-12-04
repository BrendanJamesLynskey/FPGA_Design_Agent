# Brief 283 pre-registration: re-measure the IP library's characterisation with a timed boundary

Written 2026-12-04 (clock: `date` 15:5x GMT), before any Vivado run of this brief. Planner: Session A; executor: Sonnet 5.5 sub-agent.

## Question

The 18 characterisation files `ip_lib/*/char/<part>.json` (dated 2026-11-12 to 2026-11-27) were measured with the clock on port `clk` only and every I/O path unconstrained.
Since briefs 274 and 276, block-alone builds time the boundary. How much do the library's WNS and Fmax figures, which the IP lookup reads, change when the boundary is timed?

## What is re-run

All 68 rows of all 18 files, nothing chosen: every variant at every characterisation point, each part's own file, at the file's own `clock_ns`:

| Part | Blocks (rows) |
|---|---|
| xc7a100tcsg324-1 | adc_histogram (4), arp_responder (2), crc32_step (2), dds_awg (4), eth_mac_rgmii (4), fir (12), icmp_echo (4), igmp_join (2), ipv4_udp_rx (2), ipv4_udp_tx (4), mdio_master (2) = 42 |
| xck26-sfvc784-2LV-c | arp_responder (2), icmp_echo (4), igmp_join (2), ipv4_udp_rx (2), ipv4_udp_tx (4), sg_dma (6) = 20 |
| xc7z020clg484-1 | sg_dma (6) = 6 |

Order of running (fixed now): the xc7a100t blocks alphabetically, then the K26 blocks alphabetically, then sg_dma on xc7z020. If a stop rule (below) interrupts the run, the rows
not reached are listed as missing, and no row is chosen or dropped by its result.

## Settings (unchanged defaults, none tuned)

- Vivado 2026.1 (`/opt/Xilinx/2026.1`), through `python -m flow.ipchar <block> --part <part>`, the real `flow/ipchar.tcl`, one thread, place and route.
- `FDA_OOC_IO_DELAY_FRAC` unset (default 0.25 of the period, input and output); `FDA_OOC_IO_REF` unset (default `insertion`: a virtual clock carrying the block's own measured clock insertion);
  `FDA_OOC_CLK_SRC` unset (HD.CLK_SRC BUFGCTRL_X0Y16 on 7-series and Zynq-7000; none on the K26, where the site was not measured, so its insertion is whatever the tool reports for the unbuffered clock).
- First check: `flow/ipchar.tcl` on main already sources `flow/ooc_boundary.tcl` when `ipchar(io_frac) > 0` and `flow/ipchar.py` writes `io_frac` from `ooc_clock_src.io_fraction()`.
  A `--dry-run` and the Vivado log's `ooc_boundary:` lines confirm it per run.
- Old figures are never overwritten: a copy of every old file is in `before/`, and each re-measured row carries `before_boundary` (old WNS, Fmax and LUT/FF). The lookup reads the row's own
  `wns_ns` and `fmax_mhz`, i.e. the new, timed figures.

## Control (placement noise)

Brief 272 saw a 0.56 ns spread between placements of the same design, so a drop alone is not an effect. Two ways to separate them, both fixed now:

1. **Path evidence.** Each new row records whether the worst setup path starts at an input port, ends at an output port, both, or neither (`worst_path_port`). A row whose worst path
   is at a port is attributed to the boundary; a row whose worst path is still register to register is a candidate for noise or for the changed clock arrival, not for the boundary.
2. **Same-flow control re-run, boundary off.** After the main run, the same rows are re-run through the same flow with `FDA_OOC_IO_DELAY_FRAC=0` into a separate build directory
   (`--build-dir build/ipchar_ctl --no-record`, nothing in `ip_lib` touched). Control vs old figures gives the run-to-run spread of the unchanged flow (tool, machine and placement
   seed-by-netlist noise since November); new vs control gives the boundary effect with the spread removed. If time or usage forbids the whole control, it covers the 42 xc7a100t
   rows first (same order as above), then K26, and the report states what was covered.

## What is reported

Per row: old and new WNS, old and new Fmax estimate (`fmax_mhz`, the figure the lookup uses, and `fmax_setup_mhz`), the change in percent, whether the worst path starts or ends at a port,
old and new LUT and FF counts (placement-noise check; a boundary does not change the netlist, so a change in LUT/FF counts means synthesis moved), and the control figures where run.
Per block: the worst Fmax change. Overall: how many rows drop by more than 3 % in `fmax_mhz`, how many of those have the worst path at a port, how many of them also exceed the control spread.
Variant ranking: for a fixed query per block with two or more variants (the characterised points, `flow/ipvariants.py` `variant_costs` / `choose` with each objective that reads Fmax), whether
the order changes between before and after. Nulls are stated first. Every figure comes from a committed file under `results/283_ipchar_timed_boundary/`.

## Stop rules

- Weekly usage 75 % (`_handoff/usage_check.sh`, checked at the start and about every 20 minutes): stop, commit and push what is measured, report `BLOCKED:` with the missing rows.
- Slot not granted within 3 hours: `BLOCKED:`.
- A row that errors is recorded with its error, not retried more than once, and is never replaced by another.

## Amendment 1 (2026-12-04, after the main run and the first 41 control rows, before any re-run of a row)

Seen: `eth_mac_rgmii` `lutram` at `SF_DEPTH` 32768 came out of the main run with 222 LUTs (the store-and-forward buffer pruned at synthesis: about 100
"unused and will be removed" warnings for `g_sf.u_sf/g_lutram`), while the control run of the same parameters, same RTL and same synthesis input has 9024 LUTs and the old row
9027. Synthesis does not see the boundary constraints, so this row cannot be an effect of the boundary; it is a different netlist from an unexplained tool event.
Rule, fixed now and applied to every row without looking at its timing: **a row whose LUT count differs from the control run's by more than 5 % is re-run once with the same
settings (boundary on), in a separate build directory; the re-run replaces the row in the characterisation file if its netlist matches the control's (within 5 %), and the first
result stays in the records under `first_run`. If the re-run also differs, the row keeps the first result and is flagged `netlist differs from the control`.** The other rows stay
as run. Timing never decides which rows are re-run.
