# Brief 283: the IP library's characterisation, re-measured with a timed boundary

Plain headline: **timing the block boundary lowers the library's Fmax figures for most blocks that have input-to-register paths: 31 of 68 rows lose more than 3 % (23 of 42 on the Artix-7, 8 of 20 on the Kria K26, 0 of 6 on the Zynq-7000), the worst by 26.4 % (arp_responder, Kria K26 -2LV), and the median row moves by -2.3 %.** In 28 of those 31 rows the drop is beyond what the unchanged flow re-run does by itself and the worst path now starts at an input port, ends at an output port, or both; 30 rows still have a register-to-register worst path and are unchanged within noise. 18 rows missed their target clock before and 33 do now. One part, one clock per file, one placement per row, an assumed boundary budget; see the limits.

## Setup

- Vivado 2026.1, one thread, place and route, through `python -m flow.ipchar <block> --part <part>` and the real `flow/ipchar.tcl`, at each file's own `clock_ns`; defaults for everything else (`FDA_OOC_IO_DELAY_FRAC` 0.25, `FDA_OOC_IO_REF` insertion, `FDA_OOC_CLK_SRC` default). Pre-registration: [PREREG.md](PREREG.md) (committed before any run), with one dated amendment.
- All 68 rows of the 18 char files: 42 on xc7a100t-1 (11 blocks), 20 on xck26-2LV (6 blocks), 6 on xc7z020-1 (sg_dma). No row dropped or chosen.
- Check first: `flow/ipchar.tcl` already sources `flow/ooc_boundary.tcl` when `ipchar(io_frac)` is above 0 and `flow/ipchar.py` writes it from `ooc_clock_src.io_fraction()`; the Vivado logs show an `ooc_boundary:` line for every job (delay one quarter of the period on every input and output, reference `fda_io_ref`, insertion about 1.6 ns on the Artix-7 and Zynq-7000 after placement, about 0.04 ns on the K26, where `HD.CLK_SRC` is not set). No flow fix was needed.
- Control: the same rows, the same flow, the same tool, `FDA_OOC_IO_DELAY_FRAC=0` (the old behaviour), into `build/ipchar_ctl` without touching any char file. It separates the boundary from tool, placement and RTL drift since the old files were made.
- Code added: `flow/ipchar.py` records `worst_path_port` per row (from the Source and Destination lines of `timing_worst_setup.rpt`), keeps the earlier figures in `before_boundary`, writes `boundary` and a new `flow` text in each file, and takes `--build-dir` and `--no-record`; `flow/net/ipdoc.py` says in each README that the ports are timed. Test: `flow/tests/test_283_ipchar_boundary.py`.

## Result by block

Fmax is `fmax_mhz` (the figure the lookup reads; setup-derived, capped by the clock buffer, which never binds here). Change = new against old. Control spread = the same flow with the boundary off against the old row.

| Block (part) | Rows | Worst Fmax change | Worst WNS change (ns) | Rows with the worst path at a port |
|---|---|---|---|---|
| adc_histogram (Artix-7 xc7a100t-1) | 4 | -1.1 % | -0.075 | 0 |
| arp_responder (Artix-7 xc7a100t-1) | 2 | -16.7 % | -1.323 | 2 |
| arp_responder (Kria K26 -2LV) | 2 | -26.4 % | -1.247 | 2 |
| crc32_step (Artix-7 xc7a100t-1) | 2 | -12.7 % | -0.503 | 2 |
| dds_awg (Artix-7 xc7a100t-1) | 4 | -6.9 % | -0.397 | 1 |
| eth_mac_rgmii (Artix-7 xc7a100t-1) | 4 | -11.7 % | -0.939 | 4 |
| fir (Artix-7 xc7a100t-1) | 12 | -20.6 % | -0.843 | 9 |
| icmp_echo (Artix-7 xc7a100t-1) | 4 | -7.6 % | -0.601 | 2 |
| icmp_echo (Kria K26 -2LV) | 4 | -11.7 % | -0.513 | 3 |
| igmp_join (Artix-7 xc7a100t-1) | 2 | -0.1 % | -0.008 | 0 |
| igmp_join (Kria K26 -2LV) | 2 | -4.1 % | -0.179 | 2 |
| ipv4_udp_rx (Artix-7 xc7a100t-1) | 2 | -4.0 % | -0.312 | 1 |
| ipv4_udp_rx (Kria K26 -2LV) | 2 | -7.5 % | -0.332 | 2 |
| ipv4_udp_tx (Artix-7 xc7a100t-1) | 4 | -0.8 % | -0.057 | 0 |
| ipv4_udp_tx (Kria K26 -2LV) | 4 | -15.2 % | -0.580 | 4 |
| mdio_master (Artix-7 xc7a100t-1) | 2 | -12.0 % | -0.444 | 2 |
| sg_dma (Zynq-7000 xc7z020-1) | 6 | +0.0 % | +0.000 | 0 |
| sg_dma (Kria K26 -2LV) | 6 | -3.2 % | -0.100 | 2 |

Worst-path kinds over all rows: register to register 30, starts at an input port 30, ends at an output port 6, both (a combinational port-to-port path) 2.

## Noise or effect

- The control (boundary off, same flow) reproduces the old figures within a median of 1.6 % of Fmax on the Artix-7 (largest 8.9 %, 13 of 41 rows beyond 3 %), exactly on the K26 (median 0.0 %, largest 0.0 %) and within a median of 1.4 % on the Zynq-7000 (largest 4.8 %). The Artix-7 spread is the placement spread brief 272 saw; the K26 flow is repeatable run to run.
- Of the 31 rows that lose more than 3 % against the old figure, 28 also lose more than 3 % against the control, and 28 of those have the worst path at a port. The other 3 (dds_awg, eth_mac_rgmii, icmp_echo) are inside the control's spread and are counted as noise.
- 2 of the 31 rows that lose more than 3 % keep a register-to-register worst path (dds_awg lut, icmp_echo lutram): their change is not the boundary's doing as a timing path; it is placement, or a netlist change (next point).
- Rows that gain more than 3 % against the old figure: 3 (icmp_echo lutram, sg_dma base); 1 of them has its worst path at a port and the rest are register to register; a boundary can only lower Fmax, so a gain is placement spread (or the netlist drift below), not an effect of the boundary.
- Netlist drift since the old files were made: 2 rows whose control LUT count differs from the old row's by more than 5 % (dds_awg bram). The RTL of dds_awg changed after the old measurement (reset conventions, 2026-11-14, brief 70); eth_mac_rgmii (2026-11-19) and mdio_master (2026-11-23) changed too, but their control LUT counts match the old rows. The new rows are the current RTL's.
- LUT count against the control: 6 rows differ by more than 5 % (pre-registration amendment 1: each re-run once, see Re-runs). In the sg_dma Zynq-7000 rows `synth_design` gives the same netlist with the boundary on and off, and `opt_design` removes about 80 more LUTs when the ports are unconstrained than when they are timed: a real, repeatable effect of the boundary on the optimiser, not noise.

## Re-runs (amendment 1)

| Block (part) | Variant at | First run LUT / FF / WNS / Fmax | Control LUT | Re-run LUT / FF / WNS / Fmax | Result |
|---|---|---|---|---|---|
| eth_mac_rgmii (Artix-7 xc7a100t-1) | SF_DEPTH 32768 | 222 / 177 / +0.052 / 125.8 | 9024 | 9035 / 5986 / -0.228 / 121.5 | replaced by the re-run |
| sg_dma (Zynq-7000 xc7z020-1) | DATA_W 32 | 527 / 479 / -3.143 / 140.0 | 486 | 527 / 479 / -3.143 / 140.0 | first result kept, flagged: netlist differs from the control |
| sg_dma (Zynq-7000 xc7z020-1) | DATA_W 32 | 531 / 482 / -2.523 / 153.3 | 490 | 531 / 482 / -2.523 / 153.3 | first result kept, flagged: netlist differs from the control |
| sg_dma (Zynq-7000 xc7z020-1) | DATA_W 64 | 549 / 426 / -2.928 / 144.3 | 505 | 549 / 426 / -2.928 / 144.3 | first result kept, flagged: netlist differs from the control |
| sg_dma (Zynq-7000 xc7z020-1) | DATA_W 64 | 544 / 429 / -2.651 / 150.4 | 501 | 544 / 429 / -2.651 / 150.4 | first result kept, flagged: netlist differs from the control |
| sg_dma (Zynq-7000 xc7z020-1) | DATA_W 128 | 610 / 417 / -2.645 / 150.5 | 521 | 610 / 417 / -2.645 / 150.5 | first result kept, flagged: netlist differs from the control |
| sg_dma (Zynq-7000 xc7z020-1) | DATA_W 128 | 606 / 420 / -2.451 / 155.0 | 511 | 606 / 420 / -2.451 / 155.0 | first result kept, flagged: netlist differs from the control |

The first result of every re-run row stays in `records/reruns.json`. Where the re-run matched the control's netlist it replaced the row in the char file; elsewhere the first result stays and is flagged here.

## What the lookup now uses, and what changed in it

- The lookup (`agent ip`, `flow/ipvariants.py`) reads each row's own `wns_ns` and `fmax_mhz`: the **new, timed figures**. The old ones are in the same row under `before_boundary` (LUT, FF, WNS, Fmax, date) and as whole files in `before/`.
- Ranking check: for each entry with two or more variants, each characterised point on each part, the order by Fmax and by throughput, and the set of variants that meet the entry's own clock, before and after (18 points; `records/ranking.json`). The order changes at 5 points and the set of variants that meet the clock changes at 7:

  - eth_mac_rgmii (Artix-7 xc7a100t-1), SF_DEPTH 4096, clock 8.0 ns: Fmax order bram > lutram unchanged; meeting the clock: bram, lutram became none.
  - eth_mac_rgmii (Artix-7 xc7a100t-1), SF_DEPTH 32768, clock 8.0 ns: Fmax order bram > lutram unchanged; meeting the clock: bram, lutram became none.
  - fir (Artix-7 xc7a100t-1), TAPS 16, FOLD 4, clock 4.0 ns: Fmax order serial > dist_ram > dsp_bram > lut_mult became serial > dsp_bram > dist_ram > lut_mult; meeting the clock: serial, dist_ram, dsp_bram became none.
  - fir (Artix-7 xc7a100t-1), TAPS 32, FOLD 8, clock 4.0 ns: Fmax order serial > dist_ram > dsp_bram > lut_mult became dist_ram > dsp_bram > serial > lut_mult; meeting the clock: serial, dist_ram, dsp_bram became none.
  - fir (Artix-7 xc7a100t-1), TAPS 64, FOLD 16, clock 4.0 ns: Fmax order serial > dsp_bram > dist_ram > lut_mult unchanged; meeting the clock: serial, dsp_bram, dist_ram became none.
  - icmp_echo (Kria K26 -2LV), BUF_BYTES 2048, clock 8.0 ns: Fmax order bram > lutram became lutram > bram; meeting the clock: bram, lutram became lutram, bram.
  - ipv4_udp_tx (Kria K26 -2LV), MAX_PAYLOAD 1472, clock 8.0 ns: Fmax order bram > lutram became lutram > bram; meeting the clock: bram, lutram became lutram, bram.

- Where nothing meets the clock, `choose` falls back to the declared order of its objective key; read such an answer as 'no variant meets this clock with a quarter-period boundary budget'.

## Things to know before reading a number

- **Port-to-port paths.** 2 rows have a combinational path from an input port to an output port as the worst path (fir `dist_ram` and `serial` at 4 ns). With a quarter of the period on each side such a path has only half the period minus its own delay, so its slack is set by the budget, not by the block's registers.
- **Fmax with an assumed budget.** `1000 / (period - WNS)` treats the slack as if the budget stayed a quarter of the period at the higher frequency. For a path at a port, the Fmax is an indication of the budget's effect, not a closure frequency; a parent that gives the block more of the period (or registers the ports) gets back what was lost.
- **The delay fraction is an assumption.** A quarter each way was chosen in brief 274 as a round budget; no parent was measured. Rows whose worst path is at a port move with it.
- **K26 has no clock-buffer model** (`HD.CLK_SRC` is set for 7-series parts only), so its insertion delay is about 0.04 ns and the boundary is timed against an almost zero-latency reference.
- Vivado 2026.1 only; one placement per row.

## Every row

<details><summary>All rows: old, control and new</summary>

| Block (part) | Variant at | Clock ns | WNS old / control / new (ns) | Fmax old / control / new (MHz) | New against old | New against control | Worst path | LUT old / control / new |
|---|---|---|---|---|---|---|---|---|
| adc_histogram (Artix-7) | dist_ram: SAMP_W 12, BIN_W 6, CNT_W 16 | 4 | -1.503 / -1.556 / -1.514 | 181.7 / 180.0 / 181.4 | -0.2 % | +0.8 % | none | 128 / 128 / 128 |
| adc_histogram (Artix-7) | dist_ram: SAMP_W 12, BIN_W 10, CNT_W 20 | 4 | -2.963 / -2.758 / -3.035 | 143.6 / 148.0 / 142.1 | -1.0 % | -4.0 % | none | 1184 / 1184 / 1176 |
| adc_histogram (Artix-7) | bram: SAMP_W 12, BIN_W 6, CNT_W 16 | 4 | -2.364 / -2.427 / -2.439 | 157.1 / 155.6 / 155.3 | -1.1 % | -0.2 % | none | 81 / 82 / 80 |
| adc_histogram (Artix-7) | bram: SAMP_W 12, BIN_W 10, CNT_W 20 | 4 | -2.562 / -2.176 / -2.533 | 152.4 / 161.9 / 153.1 | +0.5 % | -5.4 % | none | 91 / 91 / 92 |
| arp_responder (Artix-7) | base: CACHE_N 4 | 8 | +1.385 / +1.471 / +0.062 | 151.2 / 153.2 / 126.0 | -16.7 % | -17.8 % | input | 514 / 514 / 514 |
| arp_responder (Artix-7) | base: CACHE_N 16 | 8 | +0.146 / +0.527 / -0.314 | 127.3 / 133.8 / 120.3 | -5.5 % | -10.1 % | input | 1126 / 1127 / 1127 |
| arp_responder (Kria) | base: CACHE_N 4 | 8 | +4.528 / +4.528 / +3.281 | 288.0 / 288.0 / 211.9 | -26.4 % | -26.4 % | input | 514 / 514 / 514 |
| arp_responder (Kria) | base: CACHE_N 16 | 8 | +3.610 / +3.610 / +2.660 | 227.8 / 227.8 / 187.3 | -17.8 % | -17.8 % | input | 1124 / 1124 / 1124 |
| crc32_step (Artix-7) | word: default | 4 | - / - / -0.524 | - / - / 221.0 | - % | - % | input | 95 / 95 / 95 |
| crc32_step (Artix-7) | byte: default | 4 | +0.551 / +0.566 / +0.048 | 289.9 / 291.2 / 253.0 | -12.7 % | -13.1 % | input | 96 / 98 / 98 |
| dds_awg (Artix-7) | bram: PHASE_W 32, LUT_W 8, OUT_W 16 | 4 | -1.452 / -1.615 / -1.551 | 183.4 / 178.1 / 180.1 | -1.8 % | +1.1 % | none | 113 / 133 / 133 |
| dds_awg (Artix-7) | bram: PHASE_W 32, LUT_W 12, OUT_W 16 | 4 | -1.354 / -1.513 / -1.751 | 186.8 / 181.4 / 173.9 | -6.9 % | -4.1 % | input | 113 / 137 / 137 |
| dds_awg (Artix-7) | lut: PHASE_W 32, LUT_W 8, OUT_W 16 | 4 | -0.912 / -1.156 / -1.118 | 203.6 / 193.9 / 195.4 | -4.0 % | +0.8 % | none | 171 / 171 / 171 |
| dds_awg (Artix-7) | lut: PHASE_W 32, LUT_W 12, OUT_W 16 | 4 | -2.742 / -2.723 / -2.772 | 148.3 / 148.7 / 147.7 | -0.4 % | -0.7 % | none | 871 / 871 / 871 |
| eth_mac_rgmii (Artix-7) | bram: SF_DEPTH 4096 | 8 | +0.802 / +0.656 / -0.033 | 138.9 / 136.2 / 124.5 | -10.4 % | -8.6 % | output | 1015 / 1014 / 1026 |
| eth_mac_rgmii (Artix-7) | bram: SF_DEPTH 32768 | 8 | +0.901 / +0.536 / -0.038 | 140.9 / 134.0 / 124.4 | -11.7 % | -7.2 % | output | 1028 / 1030 / 1032 |
| eth_mac_rgmii (Artix-7) | lutram: SF_DEPTH 4096 | 8 | +0.473 / +0.376 / -0.036 | 132.9 / 131.2 / 124.4 | -6.4 % | -5.2 % | output | 1989 / 1992 / 1998 |
| eth_mac_rgmii (Artix-7) | lutram: SF_DEPTH 32768 | 8 | +0.040 / -0.272 / -0.228 | 125.6 / 120.9 / 121.5 | -3.3 % | +0.5 % | output | 9027 / 9024 / 9035 |
| fir (Artix-7) | dsp_bram: TAPS 64, DATA_W 12, COEF_W 12, FOLD 16 | 4 | +0.326 / +0.057 / -0.148 | 272.2 / 253.6 / 241.1 | -11.4 % | -4.9 % | input | 285 / 287 / 287 |
| fir (Artix-7) | dsp_bram: TAPS 16, DATA_W 16, COEF_W 16, FOLD 4 | 4 | +0.256 / +0.277 / -0.147 | 267.1 / 268.6 / 241.1 | -9.7 % | -10.2 % | input | 363 / 362 / 361 |
| fir (Artix-7) | dsp_bram: TAPS 32, DATA_W 16, COEF_W 16, FOLD 8 | 4 | +0.204 / +0.244 / -0.188 | 263.4 / 266.2 / 238.8 | -9.3 % | -10.3 % | input | 375 / 381 / 378 |
| fir (Artix-7) | dist_ram: TAPS 64, DATA_W 12, COEF_W 12, FOLD 16 | 4 | +0.287 / +0.347 / -0.316 | 269.3 / 273.7 / 231.7 | -14.0 % | -15.3 % | input | 349 / 349 / 352 |
| fir (Artix-7) | dist_ram: TAPS 16, DATA_W 16, COEF_W 16, FOLD 4 | 4 | +0.368 / +0.265 / -0.401 | 275.3 / 267.7 / 227.2 | -17.5 % | -15.1 % | input | 448 / 448 / 449 |
| fir (Artix-7) | dist_ram: TAPS 32, DATA_W 16, COEF_W 16, FOLD 8 | 4 | +0.289 / +0.287 / -0.095 | 269.5 / 269.3 / 244.2 | -9.4 % | -9.3 % | input and output | 468 / 468 / 467 |
| fir (Artix-7) | serial: TAPS 64, DATA_W 12, COEF_W 12, FOLD 16 | 4 | +0.748 / +0.732 / -0.095 | 307.5 / 306.0 / 244.2 | -20.6 % | -20.2 % | input and output | 193 / 194 / 196 |
| fir (Artix-7) | serial: TAPS 16, DATA_W 16, COEF_W 16, FOLD 4 | 4 | +0.482 / +0.483 / -0.105 | 284.3 / 284.3 / 243.6 | -14.3 % | -14.3 % | input | 181 / 178 / 182 |
| fir (Artix-7) | serial: TAPS 32, DATA_W 16, COEF_W 16, FOLD 8 | 4 | +0.575 / +0.556 / -0.208 | 292.0 / 290.4 / 237.6 | -18.6 % | -18.2 % | input | 190 / 189 / 192 |
| fir (Artix-7) | lut_mult: TAPS 64, DATA_W 12, COEF_W 12, FOLD 16 | 4 | -3.905 / -4.039 / -3.880 | 126.5 / 124.4 / 126.9 | +0.3 % | +2.0 % | none | 12037 / 12079 / 12119 |
| fir (Artix-7) | lut_mult: TAPS 16, DATA_W 16, COEF_W 16, FOLD 4 | 4 | -4.532 / -4.434 / -4.542 | 117.2 / 118.6 / 117.1 | -0.1 % | -1.3 % | none | 5377 / 5403 / 5394 |
| fir (Artix-7) | lut_mult: TAPS 32, DATA_W 16, COEF_W 16, FOLD 8 | 4 | -5.490 / -5.594 / -5.562 | 105.4 / 104.2 / 104.6 | -0.8 % | +0.4 % | none | 10126 / 10122 / 10135 |
| icmp_echo (Artix-7) | bram: BUF_BYTES 2048 | 8 | +0.766 / +0.610 / +0.762 | 138.2 / 135.3 / 138.2 | +0.0 % | +2.1 % | input | 379 / 378 / 378 |
| icmp_echo (Artix-7) | bram: BUF_BYTES 16384 | 8 | +0.787 / +0.524 / +0.186 | 138.6 / 133.8 / 128.0 | -7.6 % | -4.3 % | input | 382 / 382 / 382 |
| icmp_echo (Artix-7) | lutram: BUF_BYTES 2048 | 8 | +0.305 / +0.194 / +0.044 | 130.0 / 128.1 / 125.7 | -3.3 % | -1.9 % | none | 880 / 887 / 885 |
| icmp_echo (Artix-7) | lutram: BUF_BYTES 16384 | 8 | -1.615 / -1.161 / -1.121 | 104.0 / 109.2 / 109.6 | +5.4 % | +0.4 % | none | 4407 / 4406 / 4406 |
| icmp_echo (Kria) | bram: BUF_BYTES 2048 | 8 | +3.765 / +3.765 / +3.767 | 236.1 / 236.1 / 236.2 | +0.0 % | +0.0 % | input | 397 / 397 / 397 |
| icmp_echo (Kria) | bram: BUF_BYTES 16384 | 8 | +4.132 / +4.132 / +3.619 | 258.5 / 258.5 / 228.3 | -11.7 % | -11.7 % | input | 412 / 412 / 411 |
| icmp_echo (Kria) | lutram: BUF_BYTES 2048 | 8 | +3.754 / +3.754 / +3.913 | 235.5 / 235.5 / 244.7 | +3.9 % | +3.9 % | none | 823 / 823 / 823 |
| icmp_echo (Kria) | lutram: BUF_BYTES 16384 | 8 | +1.877 / +1.877 / +1.883 | 163.3 / 163.3 / 163.5 | +0.1 % | +0.1 % | input | 3858 / 3858 / 3859 |
| igmp_join (Artix-7) | base: default | 8 | +0.198 / +0.082 / +0.205 | 128.2 / 126.3 / 128.3 | +0.1 % | +1.6 % | none | 1009 / 1014 / 1010 |
| igmp_join (Artix-7) | base: default | 8 | +0.169 / +0.053 / +0.161 | 127.7 / 125.8 / 127.6 | -0.1 % | +1.4 % | none | 1506 / 1509 / 1514 |
| igmp_join (Kria) | base: default | 8 | +3.793 / +3.793 / +3.614 | 237.7 / 237.7 / 228.0 | -4.1 % | -4.1 % | input | 1024 / 1024 / 1024 |
| igmp_join (Kria) | base: default | 8 | +3.692 / +3.692 / +3.570 | 232.1 / 232.1 / 225.7 | -2.8 % | -2.8 % | input | 1502 / 1502 / 1502 |
| ipv4_udp_rx (Artix-7) | base: N_PORTS 4 | 8 | +0.514 / +0.055 / +0.425 | 133.6 / 125.9 / 132.0 | -1.2 % | +4.8 % | none | 469 / 468 / 468 |
| ipv4_udp_rx (Artix-7) | base: N_PORTS 8 | 8 | +0.459 / +0.704 / +0.147 | 132.6 / 137.1 / 127.3 | -4.0 % | -7.1 % | input | 509 / 509 / 508 |
| ipv4_udp_rx (Kria) | base: N_PORTS 4 | 8 | +3.896 / +3.896 / +3.564 | 243.7 / 243.7 / 225.4 | -7.5 % | -7.5 % | input | 447 / 447 / 447 |
| ipv4_udp_rx (Kria) | base: N_PORTS 8 | 8 | +3.360 / +3.360 / +3.250 | 215.5 / 215.5 / 210.5 | -2.3 % | -2.3 % | input | 487 / 487 / 487 |
| ipv4_udp_tx (Artix-7) | bram: MAX_PAYLOAD 1472 | 8 | +1.283 / +1.333 / +1.344 | 148.9 / 150.0 / 150.2 | +0.9 % | +0.1 % | none | 498 / 498 / 498 |
| ipv4_udp_tx (Artix-7) | bram: MAX_PAYLOAD 8972 | 8 | +0.973 / +1.092 / +0.957 | 142.3 / 144.8 / 142.0 | -0.2 % | -1.9 % | none | 481 / 481 / 481 |
| ipv4_udp_tx (Artix-7) | lutram: MAX_PAYLOAD 1472 | 8 | +1.006 / +0.987 / +0.949 | 143.0 / 142.6 / 141.8 | -0.8 % | -0.6 % | none | 881 / 881 / 881 |
| ipv4_udp_tx (Artix-7) | lutram: MAX_PAYLOAD 8972 | 8 | +0.005 / -0.115 / +0.059 | 125.1 / 123.2 / 125.9 | +0.6 % | +2.2 % | none | 2654 / 2658 / 2658 |
| ipv4_udp_tx (Kria) | bram: MAX_PAYLOAD 1472 | 8 | +4.759 / +4.759 / +4.179 | 308.5 / 308.5 / 261.7 | -15.2 % | -15.2 % | input | 489 / 489 / 489 |
| ipv4_udp_tx (Kria) | bram: MAX_PAYLOAD 8972 | 8 | +4.212 / +4.212 / +4.208 | 264.0 / 264.0 / 263.7 | -0.1 % | -0.1 % | input | 531 / 531 / 531 |
| ipv4_udp_tx (Kria) | lutram: MAX_PAYLOAD 1472 | 8 | +4.328 / +4.328 / +4.316 | 272.3 / 272.3 / 271.4 | -0.3 % | -0.3 % | input | 827 / 827 / 827 |
| ipv4_udp_tx (Kria) | lutram: MAX_PAYLOAD 8972 | 8 | +3.345 / +3.345 / +3.107 | 214.8 / 214.8 / 204.4 | -4.8 % | -4.8 % | input | 2578 / 2578 / 2578 |
| mdio_master (Artix-7) | base: DIV 2 | 4 | +0.487 / +0.666 / +0.196 | 284.7 / 299.9 / 262.9 | -7.7 % | -12.3 % | input | 101 / 101 / 101 |
| mdio_master (Artix-7) | base: DIV 32 | 4 | +0.738 / +0.419 / +0.294 | 306.6 / 279.3 / 269.8 | -12.0 % | -3.4 % | input | 99 / 99 / 99 |
| sg_dma (Zynq-7000) | base: DATA_W 32 | 4 | -3.194 / -3.374 / -3.143 | 139.0 / 135.6 / 140.0 | +0.7 % | +3.2 % | none | 488 / 486 / 527 |
| sg_dma (Zynq-7000) | base: DATA_W 32 | 4 | -2.721 / -2.681 / -2.523 | 148.8 / 149.7 / 153.3 | +3.0 % | +2.4 % | none | 491 / 490 / 531 |
| sg_dma (Zynq-7000) | base: DATA_W 64 | 4 | -2.964 / -3.065 / -2.928 | 143.6 / 141.5 / 144.3 | +0.5 % | +2.0 % | none | 503 / 505 / 549 |
| sg_dma (Zynq-7000) | base: DATA_W 64 | 4 | -2.662 / -2.356 / -2.651 | 150.1 / 157.3 / 150.4 | +0.2 % | -4.4 % | none | 500 / 501 / 544 |
| sg_dma (Zynq-7000) | base: DATA_W 128 | 4 | -2.835 / -2.758 / -2.645 | 146.3 / 148.0 / 150.5 | +2.9 % | +1.7 % | none | 518 / 521 / 610 |
| sg_dma (Zynq-7000) | base: DATA_W 128 | 4 | -2.622 / -2.532 / -2.451 | 151.0 / 153.1 / 155.0 | +2.6 % | +1.2 % | none | 507 / 511 / 606 |
| sg_dma (Kria) | base: DATA_W 32 | 4 | +1.075 / +1.075 / +1.005 | 341.9 / 341.9 / 333.9 | -2.3 % | -2.3 % | none | 476 / 476 / 475 |
| sg_dma (Kria) | base: DATA_W 32 | 4 | +1.038 / +1.038 / +0.981 | 337.6 / 337.6 / 331.2 | -1.9 % | -1.9 % | none | 485 / 485 / 484 |
| sg_dma (Kria) | base: DATA_W 64 | 4 | +0.878 / +0.878 / +0.920 | 320.3 / 320.3 / 324.7 | +1.4 % | +1.4 % | none | 500 / 500 / 499 |
| sg_dma (Kria) | base: DATA_W 64 | 4 | +1.019 / +1.019 / +0.970 | 335.5 / 335.5 / 330.0 | -1.6 % | -1.6 % | none | 502 / 502 / 505 |
| sg_dma (Kria) | base: DATA_W 128 | 4 | +1.024 / +1.024 / +0.924 | 336.0 / 336.0 / 325.1 | -3.2 % | -3.2 % | output | 508 / 508 / 510 |
| sg_dma (Kria) | base: DATA_W 128 | 4 | +0.733 / +0.733 / +0.878 | 306.1 / 306.1 / 320.3 | +4.6 % | +4.6 % | output | 508 / 508 / 509 |

A dash is a missing figure: `crc32_step` `word` has no register-to-register path (old and control show no Fmax; the new row has one because the input-to-register path is now timed). The ' (Artix-7)' label is the first word of the part name.

</details>

## Records

- `before/<block>__<part>.json`: the 18 char files as they were before this brief (a copy; git history holds them too).
- `ip_lib/<block>/char/<part>.json`: the new files: the timed figures in the row, `before_boundary`, `worst_path_port`, and file-level `boundary` and `flow`.
- `records/rows.json`: one line per row, old, control and new; `records/summary.json`: the counts above; `records/ranking.json`: the lookup check; `records/reruns.json`: amendment 1.
- `records/worst_setup/`: the Vivado 2026.1 `report_timing` of each row's worst setup path (boundary timed).
- `score.py`, `apply_rerun.py`, `make_readme.py`: the scripts that produce the records and this file; they need no Vivado.

## Known gaps and limits

- One part per file, one clock per file (the entry's own), one placement per row; the Artix-7 control spread is a few percent, so rows moving by less than that are not evidence of anything.
- The control is a single re-run of each row, not a repeated measurement; the noise band is the old-against-control spread over the library's rows, not a per-row interval.
- The boundary budget (a quarter each way against a virtual clock with the block's own measured insertion) is an assumption; no parent design was measured. A different fraction would give different numbers.
- The K26 reference carries no clock-buffer insertion (about 0.04 ns): the K26 rows are timed against an almost zero-latency reference, unlike the 7-series rows (about 1.6 ns).
- Rows that gain (placement) and netlist drift from RTL changes after the old files were made are not separated from the boundary beyond the control run; the table gives all three figures.
- Power, LUT, FF and the other resource columns are as the new runs measured them; the old values of LUT and FF are in `before_boundary`. Power was not compared.
- No board run; no live model run; nothing from `_private/`.

## Reproduce

Take a heavy slot (`_handoff/take_heavy_slot.sh`), source `/opt/Xilinx/2026.1/Vivado/settings64.sh`, set `VIVADO`, then per block and part
`python -m flow.ipchar <block> --part <part>` (the timed run; rewrites `ip_lib/<block>/char/<part>.json`, the old row kept as `before_boundary`), and for the control
`FDA_OOC_IO_DELAY_FRAC=0 python -m flow.ipchar <block> --part <part> --build-dir build/ipchar_ctl --no-record`. The order and parts are in PREREG.md. About 3 hours for the timed run and 2.5 hours for the control on this machine.
Then `python3 results/283_ipchar_timed_boundary/apply_rerun.py`, `score.py` and `make_readme.py`; `python -m flow.net.ipdoc` regenerates the entry READMEs from the char files.
