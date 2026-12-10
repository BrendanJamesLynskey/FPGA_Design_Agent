# Brief 306 report: charging a real pad by drive and slew, and testing the charge on new pads

Plain headline: **a pad model built from brief 304's records alone predicted the tool's loop figure for one of three new pads within 10 % and missed the other two (15.5 % too high, 11.4 % too low), because it assumed that only the slew sets the output buffer's delay; drive does about as much (drive 12 instead of 4 took 0.70 to 0.72 ns off the buffer, fast instead of slow slew 0.53 to 0.55 ns). On the Nexys A7 drive mattered more than slew (first-failure ratios 1.47 and 1.18), and the same setting on a second bank failed at the same clock within 3 % (393.3 against 387.5 MHz).**

Interview note: a pad's delay is a fixed number of nanoseconds that depends on the output's drive and its slew, and a register packed into the pad's own logic has no route in front of it; a model that guesses which of drive and slew matters is only as good as the guess, and here the guess was half wrong.
The model was pre-registered and failed its own test, so the table was changed afterwards by labelled amendment and its fit to the new builds is not counted as a result.

## Done

- [PREREG.md](../results/306_pad_charge/PREREG.md), committed 2026-12-09 18:20 (2034643e) before any new build or board run, with the model (table from 304's reports only, formula for the loop figure), arms D (drive 4, fast), E (drive 12, slow) and F (drive 12, fast, pin K1 in bank 35), the predictions (D 183.7, E 149.4, F 183.7 MHz), the pass test (each within 10 % of the tool), the predicted board rank (C, F, D, E, B) and one amendment after the results.
- Code, off by default: [flow/pad_charge.py](../flow/pad_charge.py) with [flow/data/pad_charge_7series.json](../flow/data/pad_charge_7series.json); `pad_ports()` in `flow/ooc_clock_src.py`, an optional seventh jobs-file item in `flow/ipchar.py`, the optional argument of `ooc_boundary` in `flow/ooc_boundary.tcl`; the clause in [docs/ip_variants.md](../docs/ip_variants.md) section 6 on how to mark a pad-facing port. No library block was re-characterised.
- Three builds (of 6 allowed) in heavy slot 2, one per arm at the grid clock nearest its prediction; three board holds (13, 14 and 15 minutes, three loads each, JTAG SRAM only, nothing written to flash, board lock released after each).
- [Results README](../results/306_pad_charge/README.md) with the table per build, the comparisons, records and reproduction.

## How it was verified

- The model's pass test, applied as written: D predicted 183.7 against the tool's 159.1 MHz, E 149.4 against 168.6, F 183.7 against 182.4; one of three. Board first failures (medians of three loads): D 252.4, E 315.0, F 393.3 MHz; with 304's B 223.8 and C 387.5 the board order is F, C, E, D, B, 8 of 10 pairs as predicted, one tie, one reversed (D and E).
- Every load clean at the lowest three steps, no void steps, die 30.5 to 33.5 C, VCCINT 1.0051 to 1.0073 V, `report_power` 0.233 to 0.249 W; the six fingerprints (brief 284) are distinct.
- `flow/tests/test_306_pad_charge.py` (10 tests): the table loads and names its reports; both tables are reproduced from the committed reports; a packed port gets no fabric part; a setting not in the table raises; and the default path is unchanged: the jobs file with no pad port is byte for byte the old one, and the boundary Tcl issues exactly the old commands (run under `tclsh` with stubbed Vivado commands, checked against the pre-306 procedure). Site rebuilt, doccheck strict, test_105a, test_144 and lint: see the PR.

## What is illustrative

The amended table's loop figures for D, E and F (1.018, 0.989 and 1.021 times the tool) are in-sample: its delays were read from the same builds. One part, one die, two pins, LVCMOS33, an unpopulated connector, a pattern path standing in for a block, one placement per bitstream; B and C come from 304's builds of the day before.

## Known gaps

- The model failed its test; the table now holds four measured output (drive, slew) pairs (bank 15) and one on bank 35, nothing for other drives (8, 16), standards or parts, and raises an error for them.
- Tool figures come from one build per arm at its predicted clock; 296 and 304 saw the tool's figure move 1 to 5 % with the target.
- F's first failure has one grid step of edge noise (387.5, 393.3, 393.3 MHz; the 387.5 MHz step failed with one error in one run in that load). The pad has no connector or load.
- Raw board JSON files (about 70 000 lines each) were committed once by mistake (a `git add -A`) and untracked in the next commit; they remain in the branch history.

## Gotchas

- The pad's delay depends on drive as well as slew, so two points that change both (304's arm C) cannot be split: a model of a pad needs the four corners of the (drive, slew) square.
- The bank is part of the pad's identity for timing: bank 35's buffers were 0.05 ns faster than bank 15's.
- `run_vivado.sh` returns non-zero when the half-period split makes WNS negative; the builds are checked by `placement_id.json` and the bitstream (304's gotcha, unchanged).
- `git add -A` in a worktree whose builds write logs next to the tree commits them: add paths explicitly.

## Follow-ups for the planner

- Measure drives 8 and 16 and the two other slews' extremes (and LVCMOS18, bank 34) if the table is to serve more than the Nexys' Pmod pins; the additive fit (0.014 ns on the four measured pairs) suggests two more builds per drive would do.
- A library block with a real pad-facing port (a serialiser around `arp_responder`, say) would show whether the table's charge predicts a block's own boundary; none was run here.
- The agent's lookup could suggest drive and slew from the table when a spec names a pad clock (the loop figure moved from 149 to 183 MHz between the slowest and fastest packed setting).

## Course impact

None applied. A new fact for the I/O-timing lessons in the FPGA course (a pad's buffer delay is a function of both drive and slew, a packed register removes the route in front of the buffer; Nexys A7, slow corner, [results](../results/306_pad_charge/README.md)) goes to the planner for a course-sync brief.
