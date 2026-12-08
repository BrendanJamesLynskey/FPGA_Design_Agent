# Brief 295 report: does the board's failure clock move with die temperature, and does a hot die make adc_histogram fail?

Plain headline: **with an on-chip heater on, the 128-bit carry chain's first failure fell from 377.778 MHz (heater off, die 32 C) to 358.333 MHz (die 42 C) and 350.0 MHz (die 49 C, heater full; repeated, same), and the library's `adc_histogram`, which never failed in brief 294, failed at 450.0 MHz (42 C) and 442.857 MHz (49 C). But the heater also pulls the core supply down from 1.006 V to 0.989 V, and with the heater switched off and the die still at 37 to 39 C the failure clocks went back to the ambient values (377.778 MHz; no failure for `adc_histogram`). So the die-temperature slope the brief asked for is not established: a die 5 to 7 C warmer moves nothing by a grid step, and the 7.4 % fall at 49 C goes with 16 mV of supply sag, which is enough by itself to explain it. The adder still ran at 1.934 times the tool Fmax of its build at 49 C, `adc_histogram` at 2.634 times.** The model that did the work is Claude Sonnet 5.5; no model produced a score.

## Done

- Pre-registration first ([PREREG.md](../results/295_nexys_hot_margin/PREREG.md), committed before any build) with four dated amendments (heater size and clock after the 4 GB synthesis cap, heater size after the first power estimate, an explicit board-clock buffer after a hold failure on the board clock, and a closer heater-off control after the first hot sweep).
- A heater ([designs/b295_nexys_hot](../designs/b295_nexys_hot/README.md)): 16 banks of 832 flip-flops toggling every edge of a fixed 400 MHz clock, each bank behind a clock-enable buffer, switched by the host over the UART; three safeguards in the RTL (no temperature reading, no heat; latch at 80 C; 5 s keepalive) and the host's 75 C stop; power estimate 1.755 W and 1.730 W with all banks on, passing the 2.0 W and 85 C gate.
- A host controller that settles the die (spread 1 C or less over 60 s), holds 42 C by bank count, runs brief 294's step over a narrowed grid, and ends every stage with the heater read back off.
- Eight board loads in seven holds, each under 30 minutes, the board lock released between holds: the adder at ambient, 42 C and twice hot; `adc_histogram` at ambient, 42 C plus hot, and hot again; a heater-off control after every hot stage.
- Results README, this report, the design's handover documents, the README row, the journal line, the IP lookup note, the site entry.

## How it was verified

- Simulation: `python3 -m pytest designs/b295_nexys_hot/tests designs/b294_nexys_margin/tests` (heater control safeguards and heater banks in Icarus Verilog; the host control against a thermal model of the die: ambient, mid, hot with down-sweep and control, the 75 C stop, the keepalive, the wrong-bitstream refusal, the time limit; the grids; the register map against the host).
- Builds: `results/295_nexys_hot_margin/build_all.sh` (one heavy slot, Vivado 2026.1, memory cap 4G, 2.5 GB peak); `collect.py` reads the routed test-clock WNS and the power report.
- Board: `board_hold.sh <build> <stages>` under `_handoff/nexys_board.lock`, JTAG SRAM only; the die temperature and VCCINT are logged at the start and end of every step; `heater_off.py` read the heater back as 0 banks running after every hold. CI results are in the PR.

## What the numbers say (and do not)

- The adder's failure clock falls with the heater on (-5.1 % at 42 C, -7.4 % at 49 C) and `adc_histogram` fails at 450.0 and 442.857 MHz where it was clean before: the two hot loads of each circuit agree to the grid step.
- The heater-off control puts the failure clock back to its ambient value while the die is still 5 to 7 C above ambient at the failing clocks: temperature in that range does not move it by a grid step. At 49 C the die was not swept with the supply at its nominal value, so the temperature part of the 7 % fall is bounded only by this.
- The supply sag is 10 mV (mid) and 16 mV (hot): between the three adder points the failure clock moves by about 1.7 MHz per mV. This sensitivity to VCCINT is the finding that the data support.
- Against the tool: 1.934 times the tool Fmax (181.0 MHz) for the adder at 49 C and 0.989 V; 2.634 times (168.1 MHz) for `adc_histogram`.
- The pre-registered expectations were missed: the adder fell more than the 1 to 4 % predicted and its control did not match the hot value; `adc_histogram` failed where no failure was expected; the supply sag that was expected to be a few mV and not to matter was 16 mV and did.
- One die, one board, one routing per bitstream; the die is hot but the board is not; a failure clock here is not a safe clock.

## What is illustrative

- The heater's size and clock (13,312 flip-flops at 400 MHz), the 42 C middle point, the settle window, the control's start at 330 MHz.

## Known gaps

- See [the results README](../results/295_nexys_hot_margin/README.md#known-gaps-and-limits): temperature and supply are confounded; 49 C is the heater's reach inside the power gate (65 C not reached); one load per stage; ambient 31.2 to 32.2 C above the 31 C cap; the circuit is mostly but not entirely outside the heater's clock regions; the heater's clock tree fails the placement-stage hold estimate (the routed hold slack is positive).

## Gotchas

- A heater of 32,768 flip-flops with DONT_TOUCH did not synthesise in 4 GB (the cap was hit 777 times in 445 s); 16,384 gave 2.07 W estimated, over the board's 2.0 W; 13,312 at 400 MHz gives 1.73 to 1.76 W.
- With 16 clock-enable buffers placed in a pblock, Vivado left the 100 MHz board clock on fabric routing (no global buffer): 8.7 ns of insertion delay, hold -4 ns. An explicit `BUFG` fixed it. The flow's `power_ok` and timing gates did not catch it before the build report.
- `run_vivado.sh` refuses a build when another Vivado job runs (`FDA_VIVADO_MAX` 1 by default); a build that the slot script admitted beside another needs `FDA_VIVADO_MAX=2`.
- A cooling control that starts at the bottom of the grid is too slow: the die cools from 49 C to 37 C in about a minute, so by the failing clocks it is cool. Start it near the failure.
- A log watcher that waits for "build X rc=" matches a line from an earlier attempt of the same build; count the lines or use a new log.

## Follow-ups for the planner

- To separate the die temperature from the supply sag: warm the die without drawing core current from the same rail (a uniformly warmed board), or measure the supply at the pin with a probe during the heater run; or run the heater at a lower clock with more banks to compare sag at equal power.
- State the failure clock's sensitivity to VCCINT (about 4.5 % per 10 mV for this adder) next to any board-validated margin in the library, and say whether the figure was taken with a loaded rail.
- `adc_histogram` now has a measured failure clock under load (442.857 MHz at 49 C and 0.989 V): a stimulus that exercises its worst path every cycle would tell whether the heater simply brought a latent limit into the grid.

## Course impact

- None. No lesson of the FPGA course states how the failure clock depends on the die temperature or the core supply.
