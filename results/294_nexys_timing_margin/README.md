# Brief 294: where does logic fail on the Nexys A7, and how far is that from the tool's timing?

Plain headline: **a 128-bit carry chain first gave a wrong answer on the board at 381.25 MHz, 2.032 times the tool's routed Fmax for the same build (187.6 MHz, slow corner), in all three loads
of its bitstream; the last clean clock was 375.0 MHz every time. The first thing to fail was the top bit of the sum (bit 127, the end of the chain), a few dozen wrong cycles in 4,194,304 per run;
one step higher four bits failed and hundreds of thousands of cycles per run were wrong. The library's `adc_histogram` (dist_ram) never failed, in three loads of its bitstream up to 457.143 MHz, 2.487 times its
tool Fmax of 183.8 MHz (the highest grid step; the clock buffer's limit is 464 MHz), so for that block the test again found no limit.** The tool's negative slack is therefore very conservative on this die at
29 C: the same circuit passed 2.0 times its tool figure. The result is for one die, one board, one routing per bitstream, at about 29 C (XADC) and the nominal VCCINT (per-load values in [records/summary.md](records/summary.md)).

Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), Vivado 2026.1, JTAG SRAM loads only. The circuits, the clock sweep, the failure rule, the measures and the expected range were
written first in [PREREG.md](PREREG.md) (committed before any build); two amendments, each said so, are at its end.

## Setup

- A harness ([designs/b294_nexys_margin](../../designs/b294_nexys_margin/README.md)) that extends brief 293's: the test clock is an MMCM that the host reconfigures at run time over its DRP port through the UART (D 1 to 10,
  M, O; VCO 600 to 1200 MHz), so one bitstream serves a whole sweep. The clock actually produced is counted on the board by a 1 ms gate at every step and must be within 0.5 % of 100 MHz * M / (D * O), else the step is void.
  The XADC (die temperature, VCCINT, VCCAUX) is read at the start and end of every step.
- `add128`: a 128-bit adder, one clock from operand registers to the sum register (a chain of 32 CARRY4), with operands chosen so that the carry ripples the whole chain on about 28 % of the clocks. Every sum is compared
  on chip with a slower adder built from 16-bit segments in three stages: an error count and a 128-bit mask of every bit ever wrong. A signature of all sums is also compared with the simulation's. 2^22 cycles per run.
- `adcd`: the library's `adc_histogram`, dist_ram, in brief 293's harness with the same stimulus and reference signature (`fd2cfb8b`, 68 words), 2^21 cycles per run.
- The sweep grid is 91 achievable clocks from 100 to 464 MHz, at least 1.5 % apart ([points.py](points.py)). Per load (a fresh SRAM load of the bitstream): an up-sweep with 5 runs per step, stopped two steps after the first
  step at which all 5 runs fail (or at the top, or above 85 C), then a down-sweep back to 100 MHz. Three loads per bitstream.
- Tool Fmax is 1000 / (T - WNS) of the test clock in the post-route timing summary of the programmed bitstream, T the build's own clock (250 MHz for `add128`, 200 MHz for `adcd`).

## Measured

From [records/summary.json](records/summary.json) (made by `summarise.py` from [records/builds.json](records/builds.json) and [records/board](records/board)). The `b` builds are the registered results; see amendment 2.

| Circuit (build) | Routed WNS at build clock (ns) | Tool Fmax (MHz) | Last clean (MHz) | First failure (MHz) | All fail (MHz) | First failure / tool Fmax | Margin |
|---|---|---|---|---|---|---|---|
| `add128` (b) | -1.330 at 250 MHz | 187.6 | 375.0 (3 loads) | 381.25 (3 loads) | 381.25 (3 loads) | 2.032 | +103.2 % |
| `adcd` (b) | -0.441 at 200 MHz | 183.8 | 457.143 (top of the grid, 3 loads) | none | none | at least 2.487 | at least +148.7 % |
| `add128` (a, one load, mask lost) | -1.381 at 250 MHz | 185.8 | 375.0 | 381.25 | 381.25 | 2.052 | +105.2 % |
| `adcd` (a) | -0.904 at 200 MHz | 169.4 | not run | not run | not run | not run | not run |

What failed (`add128` b, all three loads alike):

| Clock (MHz) | Runs failing of 5 | Bits wrong (union over the 5 runs) | Wrong cycles per run (of 4,194,304) |
|---|---|---|---|
| 375.0 | 0 | none | 0 |
| 381.25 | 5 | 127 | 41 to 86 |
| 387.5 | 5 | 123, 125, 126, 127 | hundreds of thousands (per run, in the records) |
| 393.333 | 5 | 122 to 125 and others | hundreds of thousands (per run, in the records) |

Readings:

- **The first failure is the end of the chain**, as a carry-chain limit predicts: only bit 127 is late at the first failing step, then the top bits in turn. The signature differs in every failing run, and no run hung.
- **The range was just missed at the top.** The pre-registered ratio for `add128` was 1.3 to 2.0 (and for `adcd`, no failure to 464 MHz). The measured ratio is 2.032 and 2.052 for the two builds. The `adcd` expectation held.
- **Reproducibility.** The three loads of `add128_b` gave the same last-clean and first-failure steps, and the first bitstream (`add128_a`, a different routing, one load) did too (381.25 MHz). The failing step is one grid step
  wide (375.0 to 381.25 MHz, 1.7 %). The down-sweeps' highest clean clock was 375.0 MHz in every load: no hysteresis at this resolution.
- **The tool's figure moves with the routing.** `adcd` had a tool Fmax of 169.4 MHz in the first build and 183.8 MHz in the second (the same RTL apart from the width fix), 8 %; `add128` 185.8 and 187.6 MHz, 1 %.
- **Conditions.** XADC die temperature about 29 C at every step of every load (per-load ranges in records/summary.md) (the sweeps run for a few minutes each, so the die does not warm), VCCINT at the nominal rail, VCCAUX near 1.8 V. `report_power` of the builds:
  0.256 W (`add128`) and 0.238 W (`adcd`), junction 44 to 45 C. No step was stopped for temperature.
- **Flow gates.** Both `b` builds fail the flow's `setup` gate because the build clock is above the tool's Fmax, as intended; the first builds did too.

## Records

- [PREREG.md](PREREG.md): the pre-registration and its two amendments.
- [reference.json](reference.json) and [reference.py](reference.py): the simulation signatures (Icarus Verilog), the independent Python model of `add128`, and the check that `adcd` equals brief 293's.
- [points.py](points.py) (the grid), [builds.py](builds.py) (the four builds), [build_all.sh](build_all.sh) (builds in one heavy slot), [board_hold.sh](board_hold.sh) (one board hold, three loads, under the board lock),
  [collect.py](collect.py) and [summarise.py](summarise.py) make [records/builds.json](records/builds.json), [records/summary.json](records/summary.json) and [records/summary.md](records/summary.md).
- [records/board](records/board): the board results (copies of `results/board_v2/<build>.json`: every step of every load, each run's signature, word count, error count and wrong bits, the XADC readings).
  [records/first_bitstream](records/first_bitstream): the first builds' reports, hashes and the one `add128_a` load.
- [records/drp_counts.json](records/drp_counts.json): the AMD Clocking Wizard's divide-count fields for divides 1 to 64, which the simulation compares with the RTL.
- Bitstreams are not committed; their SHA-256 and build IDs are in `records/builds.json`.

## Known gaps and limits

- One die, one board, one temperature (29 C): a failure clock here says nothing about other dice, hotter or colder operation, other supply voltages or other placements, and it is the first failure of this stimulus, not a safe limit.
  Production margin needs the tool's corner, not this number.
- The `adcd` block did not fail within the clock buffer's limit, so its margin is a lower bound (2.487 times), and its failure clock is unknown. Candidate reasons, none tested: its worst path is exercised rarely by the stimulus;
  the block's logic is shallower than the tool's pessimistic corner suggests. The next test would be an `adc_histogram` stimulus built to hit the worst bin-RAM path every cycle.
- One routing per bitstream and a 1.5 % grid: the failing step is one step wide, and the tool's Fmax from one build is good to several per cent (8 % between the two `adcd` builds).
- The grid stops at 457.143 MHz (464 MHz is the BUFG limit at -1 per the knowledge pack's summary of DS181); no step above was tried.
- XADC is read at step start and end, not during a run; it cannot see nanosecond supply droop. The die did not heat during the sweeps (29 C), so a hotter die was not tried (the house rules forbid deliberate stress).
- `SIM_ASSERT_CHK(1)` (a simulation-only attribute the CI requires) was added to the XPM instances after the builds and board runs (amendment 3), and the comparison adder's carry lookahead was rewritten as a generate of the same logic for lint: the programmed bitstreams were built from the source before both changes and no board result was re-run (the simulation tests against the Python model pass).
- The first builds had a width bug that dropped the top 24 bits of the error mask (amendment 2); their one load is a replication of the first-failure clock only, and `adcd_a` was not run.
- Fractional-free clock settings only: the achievable clocks are those of integer D, M and O. Clock jitter of the MMCM at each setting was not measured; the setting with the smallest D and the highest VCO was used for each clock.
- The `adcd_b` build's 100 MHz board-clock domain had a routed slack of -0.025 ns (the UART shell and result registers); nothing visible came of it (every register read was correct), but the build is not timing-clean on that clock either.
- The adder under test is compared on chip with a slower adder on the same clock. A late path in that slower adder would also show as a mismatch; the failing bits (the top bits of the chain, starting with bit 127) and the tool's worst path (the fast adder's) both point at the adder under test, but the comparison adder's own timing was not measured separately.

## Reproduce

Each step below needs the one before it; the board steps need the board lock and run for under 30 minutes each.

```
python3 results/294_nexys_timing_margin/reference.py             # simulation signatures (about 12 minutes, no slot)
python3 results/294_nexys_timing_margin/builds.py gen            # writes designs/b294_pt_<id>/ (git-ignored)
results/294_nexys_timing_margin/build_all.sh add128_b adcd_b     # heavy slot, Vivado 2026.1, about 4 minutes each
results/294_nexys_timing_margin/board_hold.sh add128_b 3         # board lock, JTAG SRAM only, about 10 minutes for 3 loads
results/294_nexys_timing_margin/board_hold.sh adcd_b 3
python3 results/294_nexys_timing_margin/collect.py && python3 results/294_nexys_timing_margin/summarise.py
```
