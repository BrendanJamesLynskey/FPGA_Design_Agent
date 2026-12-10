# Brief 294 report: where does logic fail on the Nexys A7, and how far is that from the tool's timing?

Plain headline: **a 128-bit carry chain first gave a wrong answer on the board at 381.25 MHz, 2.032 times the tool's routed Fmax for the same build (187.6 MHz), in all three loads; the last clean
clock was 375.0 MHz every time, and the first bit to go wrong was the end of the chain (bit 127). The library's `adc_histogram` never failed up to 457.143 MHz (2.487 times its tool Fmax of 183.8 MHz), so for that block this test again
found no limit. On this die at 29 C the tool's negative slack is very conservative: a circuit with 1.33 ns of negative slack at 250 MHz ran clean at 375 MHz.** The model that did the work is Claude Sonnet 5.5; no model produced a score.

## Done

- Pre-registration first ([PREREG.md](../results/294_nexys_timing_margin/PREREG.md), committed before any build): two circuits, a clock grid of 91 points from 100 to 464 MHz, 5 runs per step, an up-sweep and a down-sweep, 3 loads per bitstream,
  the failure rule, the measures, the expected range (1.3 to 2.0 times the tool's Fmax for the adder; no failure to 464 MHz for `adc_histogram`).
- A harness ([designs/b294_nexys_margin](../designs/b294_nexys_margin/README.md)) whose test clock is an MMCM reconfigured at run time over its DRP port from the UART (the register sequence is checked in simulation against the Clocking Wizard's own tables for all 91 grid points),
  a 128-bit adder that is compared on chip with a slower adder (error count and a mask of the wrong bits), and XADC readings of die temperature and VCCINT at every step.
- Reference signatures from Icarus Verilog at full length ([reference.json](../results/294_nexys_timing_margin/reference.json)); an independent Python model of the adder test equals the RTL's.
- Four builds (Vivado 2026.1), the last two after a bug fix (amendment 2), and seven board loads in three holds: one load of the first adder build, three loads each of the two fixed builds; 82 up steps and 82 down steps per load.
- Records, README, this report, the design's handover documents, a line in the IP lookup docs, the README row, the site entry.

## How it was verified

- Simulation: `python3 -m pytest designs/b294_nexys_margin/tests` (9 tests: the DRP registers against the AMD function's output for every grid point and for illegal requests; the adder RTL against the Python model; a seeded fault on bit 100 is seen by the comparison and the signature;
  the `adc_histogram` path equals brief 293's; the host sweep against a model of the registers, with a threshold, a void step and a hang).
- Builds: `results/294_nexys_timing_margin/build_all.sh` (one heavy slot, Vivado 2026.1, memory cap 4G). `collect.py` reads the routed WNS of the test clock from the post-route timing summary.
- Board: `board_hold.sh <build> 3`, each hold under 30 minutes under `_handoff/nexys_board.lock`; JTAG SRAM only; the program step checks the device, the build ID and the power and junction gates.
- `python3 flow/doccheck.py --check --strict` and the site tests are in the PR description.

## What the numbers say (and do not)

- The adder's first failure is 2.032 times the tool Fmax in its registered build, 2.052 times in the first build (one load). The pre-registered range was 1.3 to 2.0, so the die is slightly faster than the prediction at the top; the clock at which the first bit fails is
  reproducible to the grid step (1.7 %) across three loads and two routings.
- The failing bit pattern is the one a carry-chain limit predicts (the top bit first), which is the check that the on-board comparison tests the adder and not the harness.
- `adc_histogram` (dist_ram): 3 of 3 loads clean at every step to 457.143 MHz, 2.487 times its tool Fmax. This is a lower bound on its margin; the stimulus may not exercise its worst path every cycle.
- One die, 29 C, one routing per bitstream. The tool's slow-corner Fmax and a die at room temperature are different quantities; the ratio of about 2 is a measurement of that gap for this circuit and this die, not a margin to design to.

## What is illustrative

- The particular operand rule (28 % full-ripple transitions) and the 2^22 cycles per run; the 1.5 % grid; the choice of the smallest-D, highest-VCO setting for each clock.

## Known gaps

- See [the results README](../results/294_nexys_timing_margin/README.md#known-gaps-and-limits): no hotter or colder die, one board, `adc_histogram` not driven to failure, first builds' mask bug, the comparison adder not timed separately, the `adcd_b` board clock domain at -0.025 ns.

## Gotchas

- The XPM clock-domain-crossing array width must equal the data width: 208 for 232 bits dropped the top 24 bits of the error mask silently (Vivado gave no failure); the first board run showed error counts with an empty mask.
- `flow/program.py` refuses a bitstream whose sources changed after the build (`stale bitstream`): editing RTL during a board hold makes the remaining loads of that hold fail at the program step, which is the guard working.
- `settings64.sh` of Vivado 2026.1 fails under `set -u` (unbound `PYTHONPATH`): source it with `set +u`.
- The MMCM lock and filter registers depend on CLKFBOUT_MULT: a DRP change of M without them can fail to lock. The tables come from the Clocking Wizard's header (numbers only, generated by `gen_mmcm_tab.py`).

## Follow-ups for the planner

- Drive `adc_histogram` (or another library block) to failure with a stimulus that sensitises its worst path every cycle, as this adder test does; the ratio of the adder's failure clock to its tool Fmax (about 2) is the baseline to compare against.
- The same sweep at a hotter die (a heater or a covered board, with the owner's agreement to the temperature) would give the temperature slope of the margin.
- Decide whether the library should state a board-validated margin ratio next to the single-run Fmax, with the caveat of one die.

## Course impact

- None. No lesson of the FPGA course states a margin between the tool's Fmax and failure on silicon.
