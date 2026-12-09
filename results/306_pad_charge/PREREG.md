# Pre-registration, brief 306: charge a real pad by drive and slew, and test the charge on new pads

Written 2026-12-09 18:20 (stamped with `date`), before any new build and before any board run of this brief. Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), Vivado 2026.1, the owner's one board, JTAG
SRAM loads only, never flash, no switch read (SW0 included). Background: brief 304 found a pad crossing costs 1.40 to 1.94 periods of slow-corner delay at the failure clock, where the char flow
charges 0.25 of the period on each side; 304's arm C changed drive and slew together.

## Question

(1) Does a model of the pad crossing built from 304's records alone, with absolute pad delays by drive and slew and a fabric route that is zero when the register is packed, predict the
tool's slow-corner loop figure of three new pads (two that separate drive from slew, one on a second bank) to within 10 %? (2) Does it rank those pads and 304's B and C as the board does?
(3) On the board, did drive or slew matter more?

## The model (written from 304's records only)

Table `flow/data/pad_charge_7series.json`, made by `results/306_pad_charge/model_from_304.py` from 304's slow-corner pad-path reports (`results/304_boundary_real_pin/records/paths/*_out.rpt`, `*_in.rpt`).
Keys: iostandard, drive, slew, direction, packed (`IOB TRUE`). Every entry is an absolute delay in ns with its source report. Values (all LVCMOS33):

| Direction | Drive, slew | Packed | Pad buffer (ns) | Register (ns) | Route to or from the register (ns) | Source |
|---|---|---|---|---|---|---|
| out | 4, SLOW | yes | 4.283 | 0.472 clock-to-output (OLOGIC) | 0.0 | B_b out |
| out | 12, FAST | yes | 3.033 | 0.472 | 0.0 | C_b out |
| out | 4, SLOW | no | 4.283 | 0.456 | 1.530 | A_b out |
| in | (not a function of either) | yes | 1.510 | -0.011 setup (ILOGIC) | 0.0 | B_b in |
| in | (same) | no | 1.510 | -0.031 setup | 4.243 | A_b in |

Clock terms of the loop (2 x clock uncertainty minus the two sides' clock path skews, read from the same reports; 304's four packed builds 0.388, 0.388, 0.374, 0.614): mean **0.441 ns** when
both ends are packed (unpacked: 0.358 and 0.569, mean 0.4635 ns).

**A port's charge** (what replaces the period fraction for a pad-facing port) is `pad + route`: the pad buffer plus the fabric part, which is **zero when the port's register is packed** and
the 304 route figure when it is not (output 1.530 ns, input 4.243 ns). The register's own clock-to-output or setup stays in the block's path.

**The loop figure.** With S_out the slack of the path to the pad and S_in of the path from the pad, each given half the period as the far side's allowance (304's method), the tool's
figure is Fmax_loop = 1000 / (T - (S_out + S_in)), which equals 1000 / Tmin with

    Tmin = out.reg + out.route + out.pad + in.pad + in.route + in.reg + clock term
         = (S_out_delay + S_in_delay) + setup and clock terms

where S_out_delay = out.reg + out.route + out.pad is the data-path delay of the output side and S_in_delay = in.pad + in.route that of the input side. The model's figure is that formula
evaluated from the table: for a packed pair, `Tmin = out.pad + 2.412 ns` (0.472 - 0.011 + 1.510 + 0.441), Fmax_loop = 1000 / Tmin. In-sample check, not a test: B 149.4 MHz (304's tool 150.4),
C 183.7 (304's tool 177.3 at its build clock, 184.7 at 125 MHz), unpacked A 80.3 (tool 79.2 and 80.4).

**Settings not in the table.** The table holds output pad delays for two (drive, slew) pairs only, and 304 changed both together, so 304's records cannot say which one moves the delay. The model's
rule is a stated assumption: **H_slew**, an output setting that is not in the table takes the pad delay of the entry with the same slew. The other reading, **H_drive** (same drive), is also computed
below, for information; the pass test uses H_slew.

## New arms (the b304 design, `IOB TRUE`, LVCMOS33, JTAG SRAM only)

| Arm | Drive, slew | Pin | Bank | Why |
|---|---|---|---|---|
| D | 4, FAST | JA1 (C17) | 15 | with B (4, SLOW) and C (12, FAST): slew at drive 4 |
| E | 12, SLOW | JA1 (C17) | 15 | with B and C: drive at slow slew |
| F | 12, FAST | **JC1 (K1)**, master XDC `JC[1]`, `IO_L23N_T3_35` | **35** (JA is bank 15) | the model on a second bank: same setting as C |

Arm F: Pmod JC is not populated (owner, 2026-12-08: no Pmod connector is populated), so nothing drives or loads K1; no other logic or constraint touches it; the design's only inputs are CLK100MHZ,
CPU_RESETN and the UART, and no switch is read. Bank 35 is a 3.3 V bank on this board (it holds the 100 MHz oscillator on E3 at LVCMOS33). The RTL port keeps the name `JA1` (the tracked top is
unchanged); for arm F the build's constraints place that port on K1, and a comment says so. B and C are not rebuilt: their records are 304's (same board and die, the day before).

## Predictions (stated before any build, from the table)

| Arm | Pad delay used (ns) | Tmin (ns) | **Predicted Fmax_loop, H_slew (MHz)** | For information, H_drive (MHz) | Build clock (grid point nearest the H_slew figure) |
|---|---|---|---|---|---|
| D | 3.033 (derived: slew FAST) | 5.445 | **183.7** | 149.4 | 182.857 MHz (M 64, D 7, O 5) |
| E | 4.283 (derived: slew SLOW) | 6.695 | **149.4** | 183.7 | 150.000 MHz (M 12, D 1, O 8) |
| F | 3.033 (measured, 12 FAST) | 5.445 | **183.7** | 183.7 | 182.857 MHz (M 64, D 7, O 5) |

(B 149.4 and C 183.7 for the record.) **Pass for the model: each of D, E and F within 10 % of the tool's slow-corner Fmax_loop from its new build** (|predicted - tool| / tool <= 0.10; the tool figure
as in 304: `report_timing -corner Slow` on both sides, T the build's period). Three of three is a pass, two of three is "partial" and said so, fewer is a fail. A failure on D and E that
fits H_drive better is a finding about the model's assumption, not a reason to change this section.

**Predicted rank on the board, fastest first** (first failure clock, medians of three loads): **C, F, D, E, B**. The model alone gives two ties (C = F = D at 183.7 and B = E at 149.4); the order within
them is a guess: C and F are the same setting (expected not separable, within 3 %), the fast-slew group (C, F, D) above the slow-slew group (E, B), and within a group the stronger drive higher
(C, F above D; E above B, expected within or near the 3 % band). Board and tool ratios are expected between 1.4 and 2.3 (304: 1.49 to 2.19, with the fast pad at the top).

## Builds

At most 6. **One build per arm is enough**: each arm is built at the grid clock nearest its prediction, so the tool's period is the one the prediction is about (304 needed second builds because its
first builds were at a clock 1.4 to 2.5 times too fast). Builds D_a, E_a, F_a. A rebuild (suffix `_b`, at the grid clock nearest the first build's tool figure, one per arm at most) happens only if a
build gives no routed bitstream or its loop slack is below -1.50 ns; the first build is then kept as tool figure only. Three builds are held in reserve; none is planned. Every Vivado run, analysis
included, goes through `take_heavy_slot.sh` (peak declared 4G, the default for a design without a measured figure; the first run's peak RSS is recorded). A build is never started while a board hold runs: builds first.

## The board measure (304's harness and grid)

`board_check.py --runs 3`, 134 clocks from 50 to 464 MHz (each at least 1.5 % above the last), 5 runs per step, up-sweep stopped two steps after the first all-fail step, at 464 MHz, at 85 C or at a hung
test, then a down-sweep; a step is void if the measured clock is off by more than 0.5 % or LOCKED is not seen; a failing run is any error or a wrong signature; the lowest three steps (50 to 52 MHz)
must be clean (else the sweep is not a valid measurement). `f_first` of a load is the lowest failing grid clock; a bitstream's value is the median of its three loads. XADC die temperature, VCCINT and
VCCAUX at the start and end of every step; stop at 85 C. Each hold is under 30 minutes (one build per hold), through `_handoff/nexys_board.lock`. A difference under 2 grid steps (about 3 %) is
"not separable" (placement noise about 3 %, briefs 299 and 301). Never flash.

## Comparisons

1. **Model against tool**, arms D, E, F: predicted / tool Fmax_loop (the pass test above).
2. **Rank**: the board's order of D, E, F, B, C against the predicted order; reported as the list and as the number of pairs ordered as predicted (of 10), with pairs within 3 % counted as ties.
3. **Drive or slew.** Slew effect = geometric mean of f_first(D)/f_first(B) and f_first(C)/f_first(E); drive effect = geometric mean of f_first(E)/f_first(B) and f_first(C)/f_first(D). "Mattered
   more" is the one whose absolute log is larger; the same two numbers from the tool's Fmax_loop are given beside them. B and C are 304's board values (223.810 and 387.500 MHz).
4. **Board over tool** per arm (304: 1.49 to 2.19), and the share of the failure period taken by the two pad sides, as 304.

## Code (default off)

`flow/pad_charge.py` (the table, the loop figure, the charge), an opt-in `pad_ports` setting for block-alone runs in `flow/ooc_clock_src.py` / `flow/ipchar.py` / `flow/ooc_boundary.tcl` (environment
variable `FDA_OOC_PAD_PORTS`), which replaces the period fraction of the named ports with the table's absolute delays. With no pad port the generated jobs file and the Tcl procedure's constraints are
byte-identical to today's (tested). No library block is re-characterised.

## Expected results (guesses, written before any build)

D and E come out as H_slew says within 10 % (the tool's pad delay depends on slew far more than on drive); F is within 5 % of C's figure with a small clock-skew difference from the other bank's clock
region; the board puts C and F within 3 % of each other; slew matters more than drive on the board. The most likely failure of the model is D or E if the pad delay depends on drive as well as slew.

## Not claimed

Other pins beyond JA1 and K1, other I/O standards, a pad with a connector or load, other dice, temperatures or voltages; the table is two output settings of one standard and one die; D and E use an
assumption, not a measurement; the loop figure is two port paths with a half-period split, not an STA result for an external device, and counts the clock uncertainty twice. One placement per bitstream. The first failure of this pattern is not a safe limit.

## Amendments

Any choice made after seeing a result is added here, dated, with the word "amendment".

### Amendment 1, 2026-12-09 19:15, after the three builds and the three board holds were read

Made after seeing every result in this brief; none of it changes a prediction, a pass test or a result above.

1. **The model's assumption H_slew failed and the table was changed.** The pass test above is applied as written and gives **one of three** (F; D was 15.5 % above the tool's figure, E 11.4 % below). The three
   builds' pad-path reports measured what the 304 records could not separate: output buffer 3.737 ns at drive 4 with fast slew (H_slew said 3.033) and 3.565 ns at drive 12 with slow slew (H_slew said
   4.283), so drive moves the delay about as much as slew (0.72 and 0.70 ns for drive 4 to 12, 0.55 and 0.53 ns for slow to fast). The table in `flow/data/pad_charge_7series.json` (made by
   `results/306_pad_charge/table_v2.py`) now holds the measured pad delays of D, E and F, each naming its report, with the **bank as an added key** (arm F's bank-35 buffers were 0.05 ns faster than bank 15's:
   output 2.983 against 3.033 ns, input 1.461 against 1.510 ns), and the clock term is the mean over seven packed builds (0.4637 ns). The assumption is gone: a setting that is not in the table raises
   an error. The amended table's loop figures for D, E and F (162.0, 166.7, 186.3 MHz; 1.018, 0.989 and 1.021 times the tool) are **in-sample** and are not a test of anything. The
   table that made the predictions is kept as `records/pad_charge_table_v1_from_304.json` (byte-identical to the file pushed with this PREREG) and the predictions as `records/predictions.json`.
2. **The ranking test counts pairs.** The PREREG asked for the predicted rank and the board's; the comparison is reported as pairs (of 10) ordered as predicted, tied within 3 %, or reversed, as written in
   Comparisons 2, with the pairs counted in `summarise.py`.
3. **Run-time facts, not choices:** no rebuild was needed (the loop slacks were -0.816, +0.735 and -0.013 ns, inside the rebuild rule's range); the board holds took 13, 14 and 15 minutes; the first peak
   figure of this design's build (scope anonymous peak 2.28 to 2.30 GiB) is recorded for later heavy-slot declarations.
