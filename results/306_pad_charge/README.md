# Brief 306: charge a real pad by drive and slew, and test the charge on new pads

Plain headline: **a pad model built from brief 304's records alone predicted the tool's loop figure for one of three new pads within 10 % (the same setting on a second bank, 0.7 % off), and missed the other two (15.5 % too high and 11.4 % too low), because it assumed the output buffer's delay depends on the slew only: on this part drive 12 instead of 4 took 0.70 to 0.72 ns off the buffer, slow to fast slew 0.53 to 0.55 ns. On the board drive mattered more than slew (a first-failure ratio of 1.47 against 1.18), the board's order of the five pads matched the predicted order in 8 of 10 pairs (one tie, one pair reversed), and the same setting on a second bank failed at the same clock within 3 % (393.3 against 387.5 MHz).**

Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), Vivado 2026.1. The model, the arms, the predictions, the pass test, the board measure and the comparisons were written first in [PREREG.md](PREREG.md) (committed 2026-12-09 18:20, commit 2034643e, before any new build or board run); one amendment (after the results) is at its end.

## Setup

- Design: brief 304's loop harness unchanged ([designs/b304_nexys_realpin](../../designs/b304_nexys_realpin)): one pad pin driven and read back by one `IOBUF`, registers packed into the pad's input/output logic (`IOB TRUE`), 2^20 bits per run, errors counted. Nothing drives the pin (the Pmod connectors are not populated, owner 2026-12-08), no switch is read (SW0 included).
- Arms (LVCMOS33, all packed): **D** drive 4, fast slew, pin C17 (Pmod JA1, bank 15); **E** drive 12, slow slew, C17; **F** drive 12, fast slew, **K1 (Pmod JC1, bank 35)**. In F the RTL port keeps the name `JA1` and the build's constraints place it on K1 (a comment in the generated XDC says so). B (drive 4 slow) and C (drive 12 fast) are brief 304's builds and board records, not rebuilt (same board and die, the day before).
- Model ([flow/pad_charge.py](../../flow/pad_charge.py), table [flow/data/pad_charge_7series.json](../../flow/data/pad_charge_7series.json)): absolute slow-corner delays by iostandard, drive, slew, direction, packed and bank; a port's charge is the pad delay plus a fabric route that is zero when packed; `Fmax_loop = 1000 / (out.reg + out.route + out.pad + in.pad + in.route + in.reg + clock term)`. The pre-registered table held 304's two output settings and assumed the slew alone sets the pad delay for any other.
- Builds: three (limit 6), one per arm, each at the grid clock nearest its prediction (D and F 182.857 MHz, E 150.000 MHz); no rebuild was needed. Tool figure: `report_timing -corner Slow` on both sides, loop slack = out slack + in slack, `Fmax_loop = 1000 / (T - loop slack)` (304's method, [paths.tcl](paths.tcl)).
- Board: 304's harness and grid (134 clocks from 50 to 464 MHz, 5 runs per step, 3 loads per bitstream, up-sweep stopped two steps after the first all-fail step, then down), JTAG SRAM only, nothing written to flash, XADC at every step. Holds of 13, 14 and 15 minutes, board lock released after each.

## Measured

| Build | Arm | Drive, slew, pin (bank) | Build clock (MHz) | Placement / routing hash (first 8) | Predicted `Fmax_loop` (MHz) | Tool `Fmax_loop` (MHz) | Predicted / tool | Loop slack (ns) | Out side: data path, of which buffer (ns) | In side: data path, of which buffer (ns) | Board first failure, per load (MHz) | Last clean (MHz) | Die temp (C) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| D_a | D | 4, FAST, C17 (15) | 182.857 | 853e45cf / ade3f41f | 183.7 | 159.1 | 1.155 (miss) | -0.816 | 4.210, 3.737 | 1.510, 1.510 | 252.381, 252.381, 252.381 | 246.667 | 31.08 to 33.53 |
| E_a | E | 12, SLOW, C17 (15) | 150.000 | 246aff11 / 80dba0be | 149.4 | 168.6 | 0.886 (miss) | +0.735 | 4.038, 3.565 | 1.510, 1.510 | 315.000, 315.000, 315.000 | 310.000 | 30.68 to 31.59 |
| F_a | F | 12, FAST, K1 (35) | 182.857 | e7515095 / 60dab64d | 183.7 | 182.4 | 1.007 (pass) | -0.013 | 3.456, 2.983 | 1.461, 1.461 | 393.333, 387.500, 393.333 | 387.5, 381.25, 387.5 | 30.48 to 31.34 |
| B_b (304) | B | 4, SLOW, C17 (15) | 150.000 | | 149.4 | 150.4 | | +0.017 | 4.756, 4.283 | 1.510, 1.510 | 223.810 each load | 220.000 | 31.46 to 32.18 |
| C_b (304) | C | 12, FAST, C17 (15) | 185.714 | | 183.7 | 177.3 | | -0.255 | 3.506, 3.033 | 1.510, 1.510 | 387.500 each load | 381.250 | 31.49 to 32.14 |

All six placement and routing fingerprints (brief 284; full values and bitstream SHA-256 in [records/builds.json](records/builds.json), no bitstream committed) are distinct. Every load: the lowest three steps (50 to 52 MHz) clean, no void step, VCCINT 1.0051 to 1.0073 V, `report_power` 0.233 to 0.249 W (junction 44.2 to 44.5 C at the tool's 40 C ambient). The build's scope anonymous peak was 2.28 to 2.30 GiB.

| Check (PREREG.md) | Result |
|---|---|
| Model within 10 % of the tool, D / E / F | no (+15.5 %) / no (-11.4 %) / yes (+0.7 %): **one of three**; the model fails its pass test |
| Predicted board rank C, F, D, E, B against the board's F, C, E, D, B (first failure 393.333, 387.5, 315.0, 252.381, 223.81 MHz) | 8 of 10 pairs as predicted, 1 tie (C and F, 0.985), 1 reversed (D above E was predicted; E is 1.248 times D, `board_E_over_D` in the summary) |
| Drive or slew (geometric mean of two ratios each) | board: drive 1.470, slew 1.178, **drive mattered more**; tool: drive 1.118, slew 1.055; pad buffer delay: drive 0.72 and 0.70 ns, slew 0.55 and 0.53 ns |
| Board first failure over tool `Fmax_loop` | D 1.586, E 1.868, F 2.156 (304: B 1.488, C 2.186); the fast pads are highest |
| Share of the failure period taken by the two pad sides (out / in / sum; the char flow charges 0.25 per side) | D 1.063 / 0.381 / 1.444; E 1.272 / 0.476 / 1.748; F 1.359 / 0.575 / 1.934 |

## Readings

- **The model failed where it guessed and held where it measured.** The pre-registered table had two measured output settings (4 slow, 12 fast) and borrowed the delay of the same slew for any other. D and E were those borrowed settings, and the tool's own reports gave 3.737 ns (borrowed 3.033) and 3.565 ns (borrowed 4.283). F was a measured setting on a different bank and came out at 1.007 times the tool. The other reading of 304's two points (the same drive instead of the same slew) was computed beforehand for information (D 149.4, E 183.7 MHz) and is also wrong: the delay moves with both. In the four measured pairs the effects add: 4.283 - 0.718 - 0.546 = 3.019 against 3.033 measured (0.014 ns).
- **The amended table fits the three arms (1.018, 0.989, 1.021 times the tool), which is no test**: those delays were read from the same builds. It is in the repository as the model for these four settings (nothing for any other drive, standard or part).
- **A second bank changed the buffers a little and the failure clock not at all.** In bank 35 the output buffer was 2.983 ns against 3.033 in bank 15 and the input buffer 1.461 against 1.510; F's board failure was 393.3, 387.5 and 393.3 MHz against C's 387.5 (all within one grid step of each other, ratio 0.985). One pin per bank: this says nothing about other pins.
- **Drive mattered more than slew on the board** (1.47 against 1.18), as the tool's pad delays (0.7 against 0.5 ns) and loop figures (1.118 against 1.055) also said, but the tool's two effects are closer together than the board's. The prediction that D, a fast-slew pad, would fail above E, a strong-drive pad, was wrong: E failed 1.248 times higher than D.
- **The board is above the tool as in 304, more for faster pads** (1.59, 1.87 and 2.16 against 1.49 and 2.19), in line with an output swing limit growing with clock: the first failing step of F had 62 000 to 63 000 errors per run in two loads, and one error in one run in the other (a first failure at 387.5 MHz, then all five runs failing at 393.3 MHz), so F's first-failure value carries one grid step of edge noise. D's error counts fell from 3 713 to 805 across its three loads at the same failing clock, so loads agree on the clock but not on the error count.
- **Against the expected results written first (PREREG.md).** D and E within 10 %: no. F within 5 % of C's figure: tool 182.4 against 177.3 (2.9 %): yes. Board C and F within 3 %: yes. Slew mattering more than drive: no, drive did. The most likely failure named in advance (D or E, if the pad delay depends on drive as well as slew) is what happened.

## Agent effect (the code is in place and off by default)

For a block whose ports go to a real pad, [flow/pad_charge.py](../../flow/pad_charge.py) and the opt-in `characterisation.pad_ports` list (or `FDA_OOC_PAD_PORTS`; [docs/ip_variants.md](../../docs/ip_variants.md) section 6) give those ports the table's absolute delay in place of the period fraction. The table is exact for LVCMOS33 packed at four (drive, slew) pairs on bank 15, drive 12 fast on bank 35, and the unpacked drive 4 slow pad; any other setting raises an error rather than guess. The effect worth acting on is the one this measured: for a packed pad on this part the output setting alone moves the loop's slow-corner figure from 149 MHz (drive 4, slow) to 183 MHz (drive 12, fast), and the board's first failure from 224 to 388 MHz, so a pad-facing design should pick drive and slew by this table, not leave them at the default. No library block was re-characterised and no existing char file changed (tests compare the jobs file and the boundary Tcl commands with and without pad ports).

## Records

- [PREREG.md](PREREG.md) (with amendment 1); [records/predictions.json](records/predictions.json) and [records/pad_charge_table_v1_from_304.json](records/pad_charge_table_v1_from_304.json): the predictions and the table that made them, byte-identical to the pre-registered commit.
- [records/builds.json](records/builds.json): the three builds' routed figures, pad-path data and hashes (made by [collect.py](collect.py)); [records/builds/](records/builds) the copied timing, power, utilization and gate files; [records/paths/](records/paths) the pad-path reports (slow corner setup and hold, fast corner for information, from the routed checkpoints, [paths.tcl](paths.tcl)).
- [records/board/](records/board): the board's JSON of every swept build (3 loads, every step, every run's error count and signature); [records/summary.json](records/summary.json) and [records/summary.md](records/summary.md) ([summarise.py](summarise.py)).
- [model_from_304.py](model_from_304.py) (the first table), [table_v2.py](table_v2.py) (the amended one), [predictions.py](predictions.py), [builds.py](builds.py), [build_all.sh](build_all.sh), [paths.sh](paths.sh), [board_hold.sh](board_hold.sh), [reference.json](reference.json) (the simulation reference, 304's design).
- [Report](../../reports/306_pad_charge_report.md).

## Known gaps and limits

- One part, one die at 30.5 to 33.5 C, one placement per bitstream, two pins (C17 in bank 15, K1 in bank 35), LVCMOS33 only. The table has four output (drive, slew) pairs; drives 8 and 16, other standards, other parts and other banks than the two are not measured.
- The model passed one of three pre-registered tests. D and E are the settings it guessed; F is the one it had measured. The amended table is fitted to the same builds and is not tested.
- The tool figures come from one build per arm at the predicted clock (the tool's `Fmax_loop` moved by 1 to 5 % with the target in 296 and 304); the pairs B/C and D/E/F are at different build clocks (150 to 186 MHz), and B and C are from 304's builds on the day before.
- The loop figure is two port paths with a half-period split, not an STA result for an external device, and counts the clock uncertainty twice; the pad has no connector, cable or load.
- Arm F: the RTL port is named `JA1` while the pin is JC1; the clock terms were taken as one mean for both banks.
- The flow's `setup`, `post_place_hold` and `iob_packed` gates read false in these builds for the reasons given in 304 (half-period split, no `spec.yaml` in generated build directories).
- The first failure of this pattern on this die is not a safe limit. A pad with the char flow's opt-in charge was not run on a library block (nothing re-characterised).
- The raw board JSON of each hold (about 70 000 lines each) was committed once by mistake and untracked in the next commit; it stays in the branch history.

## Reproduce

Each step needs the one before it; the builds need a heavy slot and the board steps need the board lock; commands are run from the repository root.

```
python3 results/306_pad_charge/model_from_304.py                       # the first table, from 304's reports
python3 results/306_pad_charge/builds.py gen                           # writes designs/b306_pt_<id>/ (git-ignored)
results/306_pad_charge/build_all.sh D_a E_a F_a                        # heavy slot, about 4 minutes each (also writes the pad-path reports)
results/306_pad_charge/board_hold.sh D_a 3                             # board lock, JTAG SRAM only, 13 to 15 minutes each
results/306_pad_charge/board_hold.sh E_a 3
results/306_pad_charge/board_hold.sh F_a 3
python3 results/306_pad_charge/collect.py && python3 results/306_pad_charge/table_v2.py && python3 results/306_pad_charge/summarise.py
python3 -m pytest -q flow/tests/test_306_pad_charge.py
```

`predictions.py` re-creates the predictions only with the code of the pre-registered commit (it uses the assumption that amendment 1 removed).
