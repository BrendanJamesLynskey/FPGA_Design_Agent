# Brief 304: a registered boundary through a real pin, swept on the board

Plain headline: **with the two registers at a real pad packed into the pad's input/output logic, the loop first failed on the Nexys A7 at 223.8 MHz, against 123.3 MHz with fabric registers (ratio 1.815, all three loads of each identical); the tool's loop figure said 1.899, so it ranked the two correctly and was within 0.15 of the size. A faster pad (drive 12, fast slew) moved the failure to 387.5 MHz (1.731 times the packed build), where the tool said 1.179. At the failure clock the two pad sides took 1.40 to 1.94 periods of the slow-corner delay between them, against the char flow's 0.25 of a period per side.**

Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), Vivado 2026.1. The pin, circuit, arms, constraints, tool figure, board measure, comparisons and expected results were written first in [PREREG.md](PREREG.md) (committed 2026-12-08 15:47, before any build); one amendment (made after the first builds, before any second build or board run) is at its end.

## Setup

- Pin: Pmod JA pin 1 (`C17`, bank 15, LVCMOS33), no connector fitted, nothing else drives it, no switch is read (SW0 included). One `IOBUF` with T tied low drives the pad and reads it back, so the path is fabric register, output buffer, pad, input buffer, fabric register.
- Pattern path: a 32-bit LFSR bit goes through the output register to the pad, the input register reads it back, a second register follows, and a checker compares it with the bit sent three registers earlier. The errors, a CRC of the received bits and the number of ones are counted over 2^20 bits per run (design [designs/b304_nexys_realpin](../../designs/b304_nexys_realpin), RTL in `rtl/m6_core.sv`; the reference in [reference.json](reference.json) is 0 errors). The 296 library blocks are not on this path (PREREG.md says why).
- Arms: A fabric registers (`IOB FALSE`), drive 4 mA, slow slew; B registers packed into the pad logic (`IOB TRUE`), same drive and slew; C as B with drive 12 mA and fast slew.
- Tool figure: each side is timed at the slow corner with half a period of allowance at the far side (`report_timing -corner Slow`, [paths.tcl](paths.tcl)); loop slack = output slack + input slack; `Fmax_loop = 1000 / (T - loop slack)`.
- Board: brief 296's harness (MMCM reconfigured over DRP, measured clock counted at every step, XADC at every step); 134 clocks from 50 to 464 MHz, 5 runs per step, 3 loads per bitstream, two sweeps (up, then down), a failing run is any error or a wrong signature.
- Builds: six (limit 8). The first three (A_a, B_a, C_a, all 125 MHz) are tool figures only; the second builds (A_b, B_b, C_b, at the grid clock nearest each arm's `Fmax_loop`, by the PREREG rule and amendment 1) are the results.

## Measured

| Build | Arm | Target (MHz) | Placement / routing hash (first 8) | Tool `Fmax_loop` (MHz) | Loop slack (ns) | Out side: data path, of which buffer (ns) | In side: data path, of which buffer (ns) | Board first failure, per load (MHz) | Last clean (MHz) | Die temp (C) |
|---|---|---|---|---|---|---|---|---|---|---|
| A_a | A | 125.000 | 50865c30 / 4f0ca49d | 80.4 | -4.444 | 6.269, 4.283 | 5.786, 1.510 | not swept | | |
| B_a | B | 125.000 | ef2bc07a / 0a57e1c4 | 150.0 | +1.335 | 4.756, 4.283 | 1.510, 1.510 | not swept | | |
| C_a | C | 125.000 | ea600c7e / 67f74aa1 | 184.7 | +2.585 | 3.506, 3.033 | 1.510, 1.510 | not swept | | |
| **A_b** | A | 80.519 | 6a2b52ad / 9e52405a | 79.2 | -0.205 | 6.269, 4.283 | 5.753, 1.510 | 123.333 each load | 121.429 | 31.78 to 33.82 |
| **B_b** | B | 150.000 | cf7fcc76 / 232303db | 150.4 | +0.017 | 4.756, 4.283 | 1.510, 1.510 | 223.810 each load | 220.000 | 31.46 to 32.18 |
| **C_b** | C | 185.714 | 573d3d1d / b59c5041 | 177.3 | -0.255 | 3.506, 3.033 | 1.510, 1.510 | 387.500 each load | 381.250 | 31.49 to 32.14 |

Placement and routing hashes are brief 284's fingerprints (full values in [records/builds.json](records/builds.json)); all six builds are distinct. Bitstream SHA-256 values are in the same file; no bitstream is committed. Every board load: the lowest three steps (50 to 52 MHz) were clean, no step was void, VCCINT 1.0053 to 1.0072 V, `report_power` 0.225 to 0.248 W (junction 44.1 to 44.5 C at the tool's 40 C ambient). Pad-path hold at the slow corner: the input side is met in all three builds (0.873 to 9.164 ns) and the output side is violated for A_b and C_b (-2.765 and -2.644 ns; B_b met by 8.016 ns) in the tool's half-period model, whose far-side min allowance is 0 ([records/paths](records/paths)); the board's clean steps below each failure clock show no hold failure there, and the hold figures are not used in any comparison.

| Comparison (PREREG.md) | Tool | Board | Class |
|---|---|---|---|
| B_b over A_b (packing the registers) | 1.899 | 1.815 | gain on both: the ranking is seen, the sizes are within 0.15 |
| C_b over B_b (drive 12, fast slew) | 1.179 | 1.731 | gain on both: the ranking is seen, the sizes are 0.55 apart |

| Build | Board first failure over `Fmax_loop` | Char-style `f_char` (MHz) | First failure over `f_char` | Share of the failure period, out side / in side / sum |
|---|---|---|---|---|
| A_b | 1.557 | 175.5 | 0.703 | 0.773 / 0.710 / 1.483 |
| B_b | 1.488 | 1585.6 | 0.141 | 1.064 / 0.338 / 1.402 |
| C_b | 2.186 | 1585.6 | 0.244 | 1.359 / 0.585 / 1.944 |

## Readings

- **Packing the registers is a large gain here, and the tool sees it.** In A the input register sits 4.2 ns of route from the pad (the registers are placed by the tool in the fabric), and the output register's route is 1.5 ns; packing removes both (0.0 and 0.001 ns). The board's first failure rose 81.5 %, the tool's loop figure 89.9 %. No placement-noise argument is needed: the ratio is far above the 2-step band (3 %) and the three loads of each bitstream agree to the grid step.
- **The tool is pessimistic by 1.5 to 2.2 times at 32 C**, as for fabric paths in 294 and 296 (2.2 to 2.6), a little less. Arm C is the outlier (2.19): its output side is the fast pad, which the slow-corner report derates most, and the board's first failure there may also be limited by the pad's output swing at 387 MHz rather than by a timing path (the 387.5 MHz failure produced about 46 000 to 49 000 errors per run, a half-failed signal, where B failed with 150 to 213 errors). This is not separated by the data.
- **The failing bit.** A and C failed with tens of thousands of errors in the first failing step (a pad that is mostly late or mostly short); B failed with 150 to 213 errors (an occasional miss), so B's failure is the sharp timing edge and A's and C's are broader. In every load of all three, all five runs failed at the first failing step (the first-failure and all-fail clocks are equal).
- **Against the expected results (PREREG.md).** `Fmax_loop` of A 79.2 MHz (expected 70 to 160: yes), B 150.4 (above A by 90 %, expected 5 to 60 %: more), C above B (yes). Board over tool 1.56, 1.49 and 2.19 (expected 1.0 to 2.0 and within 0.4 of one another: A and B are, C is outside and 0.63 to 0.70 from the others). B over A gain 81.5 % (expected 5 to 50 %: larger). The tool agrees with the board's class (yes). The board's first failure was below `f_char` in every arm (expected 2 to 6 times below) by 1.4, 7.1 and 4.1 times for A, B and C; for B and C `f_char` is not limiting at all (the fabric parts a block-alone run sees are 0.47 ns and 0.01 ns), and for A it is near the board. Share sum above 0.5: yes (1.40 to 1.94). Die 28 to 40 C: yes (31.5 to 33.8). Power under 0.3 W: yes (0.225 to 0.248). No failure occurred at a clock whose slow-corner loop slack is positive by more than the uncertainty: the failures are 1.5 to 2.2 times past the tool's own figure, never below it.

## Agent effect (recommendation only, the flow was not changed)

The char flow's quarter-period charge for a port is a fraction of the block's period and has no pad buffer in an out-of-context run, so for a block that sits behind a real port it understates the crossing by the pad buffers and the route to them. On this die the pad buffers alone are 1.51 ns on the input side and 3.0 to 4.3 ns on the output side (drive and slew), absolute figures that do not shrink with the period; the share of the failure period taken by the two sides was 1.40 to 1.94 against 0.5 for the char flow's two quarters. Registering a port into the pad logic removed the fabric route (4.2 ns on the input side in the unpacked build), which is where the 81 % gain came from; for an internal boundary (296, where the boundary was the worst path in one of four builds) the quarter-period charge stays the right kind of charge. The char flow's boundary charge for a real port should therefore differ from the internal one: charge the pad buffer as an absolute delay chosen from the drive and slew of the pin, charge the fabric part (route plus register) by period fraction, and credit an `IOB TRUE` register with the removal of the route. This was measured on one pin, one pattern path and one die; it is a recommendation to a later brief, not a change made here.

## Records

- [records/builds.json](records/builds.json): the six builds' routed figures, pad-path data and hashes (made by [collect.py](collect.py)); [records/builds/](records/builds) the copied timing, power, utilization and gate files; [records/paths/](records/paths) the pad-path reports (slow corner setup and hold, fast corner for information, from the routed checkpoints, made by [paths.tcl](paths.tcl)).
- [records/board/](records/board) the board's JSON of every swept build (3 loads, every step, every run's error count and signature); [records/summary.json](records/summary.json) and [records/summary.md](records/summary.md) (made by [summarise.py](summarise.py)).
- [points.py](points.py) (the grid), [builds.py](builds.py) (the builds), [build_all.sh](build_all.sh), [paths.sh](paths.sh), [board_hold.sh](board_hold.sh), [reference.py](reference.py), [records/drp_counts.json](records/drp_counts.json).
- [Report](../../reports/304_boundary_real_pin_report.md).

## Known gaps and limits

- One pin (JA1), one board, one die at 31.5 to 33.8 C, one placement per bitstream; the tool's own figure and the board are each one value per build, the placement noise of 3 % (299, 301) is not re-measured here, and the differences found are 25 to 90 %.
- The pattern path stands in for a library block; this says nothing about `arp_responder` or any block, only about a register at each side of a pad.
- The pad has no connector, cable or load; a real board's trace and a receiver add delay that this one does not.
- The tool figure is built from two port paths with a half-period split and counts the clock uncertainty twice; the loop is not an STA result for an external device. The three first builds were read first at the default corner on the input side and corrected (amendment 1).
- The three arms were rebuilt at different clocks (80.5, 150 and 185.7 MHz), so their tool figures moved with their targets (by 1 to 5 % in 296); the pairs are not at equal effort.
- The flow's `setup` gate is false in every build (the half-period split leaves the design's worst single-side slack negative by design), the `iob_packed` gate reads false for B and C because the generated build directories have no `spec.yaml` (the packing itself is confirmed from the utilization report: 2 IOB flip-flops in B_b and C_b, none in A_b, and from the 0.0 ns route in the pad-path reports); `post_place_hold` is false in all six builds.
- The first agent on this brief ran a Vivado analysis probe of about 3 GB without a heavy slot after the slot script refused it; every Vivado run since went through `take_heavy_slot.sh`. It was an analysis only, nothing was measured by it.
- The first failure of this pattern on this die is not a safe limit.
- Not measured: fast slew with drive 4, slow slew with drive 12, other pins or banks, other I/O standards, temperature.

## Reproduce

Each step needs the one before it; the builds need a heavy slot and the board steps need the board lock, and the commands are run from the repository root.

```
python3 results/304_boundary_real_pin/reference.py                     # simulation reference (no slot)
python3 results/304_boundary_real_pin/builds.py gen                    # writes designs/b304_pt_<id>/ (git-ignored)
results/304_boundary_real_pin/build_all.sh A_a B_a C_a A_b B_b C_b      # heavy slot, about 5 minutes each (also writes the pad-path reports)
results/304_boundary_real_pin/board_hold.sh A_b 3                      # board lock, JTAG SRAM only, 9 to 16 minutes each
results/304_boundary_real_pin/board_hold.sh B_b 3
results/304_boundary_real_pin/board_hold.sh C_b 3
python3 results/304_boundary_real_pin/collect.py && python3 results/304_boundary_real_pin/summarise.py
```
