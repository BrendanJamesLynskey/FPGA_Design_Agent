# Pre-registration, brief 295: does the board's failure clock move with die temperature, and does a hot die make adc_histogram fail?

Written 2026-12-07 (stamped with `date` in the commit), before any build and before any board run of this brief. Part `xc7a100tcsg324-1`
(Nexys A7-100T, speed grade -1), Vivado 2026.1, the owner's one board, JTAG SRAM loads only, no flash.

## Question

Brief 294 found the first failure of a 128-bit carry chain (`add128`) at 381.25 MHz (last clean 375.0 MHz), 2.03 times the tool's slow-corner Fmax,
at a die temperature of about 29 C (XADC), and found no failure of the library's `adc_histogram` (`adcd`) up to 457.143 MHz. Does the failure clock fall
as the die heats? Does `adcd` fail at a hot die inside the part's clocking limits (BUFG 464 MHz)?

## The heater

An on-chip load of toggling flip-flops, switched over the UART (`designs/b295_nexys_hot`, harness of brief 294 plus the heater).

- 16 banks of `HEAT_BITS` flip-flops each. Each flip-flop's input is the inverted output of its neighbour in a ring, so with the bank's clock running every
  flip-flop changes state on every clock edge. Each bank's clock passes through its own clock-enable buffer (BUFGCE): a bank that is off has no clock,
  so with every bank off the heater draws no clock power. The host sets how many banks run (a 16-bit mask).
- Its clock is a second MMCM at a fixed 300 MHz (VCO 900 MHz; 400 MHz, VCO 800 MHz, from amendment 1), separate from the test clock's MMCM; the heater's flip-flops are placed in a pblock over clock regions
  X0Y0 to X1Y1 (the lower half of the die). The circuit under test is not constrained; where the placer puts it is read from the routed design and reported, and
  the heater is "in a separate clock region" only where that shows it to be.
- Sizing rule (the only choice made after a build, and fixed here): the first build uses `HEAT_BITS` 2048. If `report_power` of that build, all banks on (the XDC
  sets the heater's flip-flop outputs to a 100 % toggle rate), gives a total on-chip power above 1.85 W, the next smaller size of {1024, 1536, 2048, 3072, 4096} is built;
  if it gives below 1.2 W, the next larger. The first size at 1.2 to 1.85 W is used. The flow's `power_ok` (2.0 W and 85 C junction at the board's
  thermal environment, per-rail limits) must pass for the build that is programmed; `boards.yaml` and the limit are not touched. The 0.15 W below the limit is
  the margin for the circuit under test at clocks above its build clock.
- Safeguards in the RTL, tested in simulation: no bank runs unless the XADC has delivered a temperature; the heater switches off and latches at an XADC reading of 80 C; it switches
  off by itself 5 s after the host's last write to its register (the host rewrites it at least every 1 s while it is on). The host stops the step and switches the heater off at once
  at 75 C or more (no planned point is above 75 C), and leaves it off at the end of every stage (a `finally`).
- Vivado's power figure is an estimate; the die temperature is read on the board (XADC) at the start and end of every step, and that is the temperature the results use.

## Temperatures and the settle rule

| Point | Heater | Target die temperature (XADC) |
|---|---|---|
| ambient | all banks off | whatever the die settles to (29 C in brief 294); at most 31 C, else the stage waits (up to 5 min) for it to cool |
| mid | the host holds the bank count that keeps the die within 1 C of the target | **42 C** |
| hot | all 16 banks (the most the power limit admits) | wherever the die settles (expected 50 to 60 C); the 65 C of the brief is not planned because the power limit stops short of it |

Settle rule: a sweep starts when the die temperature read every 5 s has a spread (highest minus lowest) of at most 1 C over the last 60 s. For the mid point the host changes the bank
count by one bank every 20 s while the die is more than 1 C from the target and the heater has not been changed in the last 20 s; the bank count then stays fixed for the rule's 60 s. A
point that is not settled 12 minutes after the heater was first switched on for the stage is swept at its last state and labelled "not settled" with the drift (C per minute) in the record.
The die temperature and VCCINT at the start and end of every step are recorded; a step is not stopped for drift.

## Clock grid, runs, failure rule

- Circuits, stimulus, reference signatures, runs per step (5), the void-step rule, the hang rule and the failure rule are brief 294's, unchanged (`designs/b294_nexys_margin/sweep.py`,
  `results/294_nexys_timing_margin/PREREG.md`, `reference.json`). The `add128` and `adcd` builds have brief 294's generics (250 MHz and 200 MHz build clocks) and the heater.
- Grid: the three lowest steps of brief 294's grid (100.0, 101.587, 103.125 MHz: the sanity steps, which must be clean at every temperature, else the stage is not a valid measurement), then
  - `add128`: every clock the MMCM can reach from 300 to 420 MHz (`points.py`, 72 points; the step is what the MMCM reaches, 0.3 to 2 %, and about 0.3 to 0.9 % from 360 to 390 MHz, where brief 294's failure was);
  - `adcd`: brief 294's 1.5 %-thinned grid from 300 to 464 MHz (26 points, the top 457.143 MHz as in 294).
  The up-sweep stops 2 steps after its first all-fail step, at the top of the grid, or at 75 C. A first failure at the lowest step of the 300 MHz block would make the clean clock unknown and
  is reported as such.
- Per temperature and circuit: one up-sweep from a fresh SRAM load (the stage list below), at the hot point also the down-sweep, from the top of the up-sweep back to 100 MHz.
- **Heater-off control at the hot point (cooling sweep):** directly after the hot up- and down-sweep the heater is switched off and the up-sweep is repeated at once while the die cools,
  with the die temperature at every step. This separates the temperature from the heater's own switching (supply noise): a failure clock that matches the hot one at a temperature
  that has already fallen, or the ambient one, says which it is. It is a control and is reported as such, not as a fourth steady temperature.
- Holds (the board is shared; each hold is under 30 minutes and the heater is off whenever the board lock is released): (1) both circuits at ambient; (2) `add128` mid then hot (with the down-sweep and the
  cooling sweep); (3) `adcd` mid then hot likewise. If a hold's time runs out the stage list is split over more holds; nothing is dropped without being reported.

## Measures

Per circuit and temperature: last clean clock, first failure, all-fail clock, failing bits (`add128`), the die temperature range and VCCINT range over the sweep, the
heater's bank count and its `report_power` figure, and the routed-timing facts of the build (WNS, worst path). The shift of the first failure from ambient: `f_first(T) / f_first(ambient) - 1`
in %, and per degree C using the mean die temperature of the steps around the failure. A shift is reported as "no measurable shift" if it is within one grid step (0.5 to 0.9 %) of the
ambient value or of the replicate (brief 294 measured 381.25 MHz three times and once more in its first bitstream: no spread at 29 C).

## Expected shift (written before any build or board run)

Basis: a 28 nm delay path slows with temperature (roughly 0.05 to 0.15 % of the delay per degree C for logic and routing in this family; the tool's own corners differ by about
10 % in delay between a 0 C and an 85 C junction at the same voltage). The tool's slow corner is process-worst, 0.95 V and 85 C; brief 294's board point was 1.005 V and 29 C. A rise of 25 to
30 C should therefore lengthen the carry chain's delay by about 1.5 to 4 %.

- `add128`: the first failure falls by **1 to 4 %** at the hot point (from 381.25 MHz to between 366 and 377 MHz), by about half of that at the mid point. The failure is a pure delay effect, so the cooling sweep
  (heater off, die still hot) should give a first failure within one step of the hot one.
- `adcd`: **no failure up to 457 MHz at any temperature** (its worst path is exercised rarely and brief 294 saw none at 29 C, 2.5 times its tool Fmax: 3 to 4 % slower is not enough to
  bring one into the grid). If one occurs it is at 400 MHz or higher.
- Heat: hot point 50 to 60 C die temperature; nothing near 75 C. VCCINT may sag by up to a few mV with the heater on; the value is recorded and not expected to matter.
- Not expected: the first failure rising with temperature. That would be a finding.

## Not claimed

One die, one board, one routing per bitstream; a hot die made by an on-chip load is hot on the die only (the board and the package are cooler than after hours of running), so this is a
statement about the die temperature the XADC reports, not about a soaked system; the temperature shift of the failure clock of this stimulus on this die is not a safe-clock figure.

## Amendments

Any choice made after seeing a result is added here, dated, with the word "amendment".

**Amendment 1, 2026-12-08 00:25, after the first build attempt and before any heater power figure or board run.** The first build (`HEAT_BITS` 2048, 16 banks, 32,768 flip-flops, heater clock 300 MHz) was
killed in synthesis at the brief's 4 GB memory cap (scope anonymous peak 4009 MiB, cap hit 777 times, exit 143, after 445 s; no timing or power report exists). The sizing rule above only covered the power
figure, so this is a new choice: `HEAT_BITS` 1024 (16,384 flip-flops, the next smaller size of the rule's list) and a heater clock of 400 MHz (second MMCM, M 8, O 2, VCO 800 MHz, inside the BUFG limit of 464 MHz)
to recover the power per flip-flop. The rest of the sizing rule (1.2 to 1.85 W estimate with all banks on) stands; if 1024 at 400 MHz gives less than 1.2 W, the heater is used as built and the hot point is
whatever it reaches (said so in the results), since a larger heater does not fit the memory cap.

**Amendment 2, 2026-12-08 00:40, after the build of amendment 1 and before any board run.** `add128_h` with `HEAT_BITS` 1024 at 400 MHz built (synthesis peak 2509 MiB, 769 s) and its `report_power`, all banks on at the
XDC's 100 % toggle rate, gave 2.074 W total on-chip (dynamic 1.852 W, static 0.222 W), junction 77.7 C: above the 1.85 W of the sizing rule and above the board's 2.0 W limit, so `power_ok` would refuse it. The rule's
list has nothing below 1024, so this is a new choice: `HEAT_BITS` 832 (13,312 flip-flops). The heater's share at 1024 was about 1.6 W for 16,384 flip-flops (0.1 mW each), so 832 is expected to give about 1.7 W total;
the build's own `report_power` decides, and if it is still above 1.85 W the next step is 768. The circuit's own slack at its 250 MHz build clock was -1.604 ns (Fmax estimate 1000 / (4 + 1.604) = 178.4 MHz for this routing), which
is recorded as the tool figure for this build; brief 294's routing gave 185.8 and 187.6 MHz, so the tool figure differs between routings (brief 294 saw the same spread), and ratios are given against the build's own figure.

**Amendment 3, 2026-12-08 01:15, after the builds of amendment 2 and before any board run.** Both 832-bit builds met the power gate (`add128_h` 1.770 W, junction 72.2 C; `adcd_h` 1.748 W, 71.8 C; `power_ok` passes for both) but their
`hold` and `post_place_hold` gates failed, which brief 294's builds did not: the routed 100 MHz board clock (`sys_clk_pin`) had no global buffer (the clock report lists 17 BUFGCTRL, the 16 heater buffers in the lower half of the die and the test clock's; the board clock's
fabric net had 8.7 ns of insertion delay at one end), giving a worst hold slack of -4.06 ns and worst setup slack of -4.33 ns inside the 100 MHz domain. This is a defect of the new design, not of the circuit under test. Fix: an explicit `BUFG` on the board clock
in `b295_nexys_hot_top.sv` and a rebuild of both builds; no other change. The first two 832-bit builds are not used for any board run; their reports are not kept as results. The routed test-clock WNS values of those builds
(-1.537 ns, -0.556 ns) are not the figures used either; the rebuilt ones are.

**Amendment 4, 2026-12-08 01:58, after the first hot sweep of `add128_h` and before any other hot sweep.** The first hot stage of `add128_h` (heater on, 16 banks) gave a first failure of 350.0 MHz at 49.2 C and VCCINT 0.989 V; the cooling control that followed (heater off, full grid
from 100 MHz) reached the failure region when the die had already cooled to 35 C and VCCINT was back at 1.006 V, and there the failure clock was 377.778 MHz again, as at ambient. The control as written therefore showed that the failure clock follows the heater being on, but the
die was no longer hot when the steps near the failure ran, so it could not say whether the cause is the die temperature or the supply sag (VCCINT 1.005 to 0.989 V, 16 mV) that the heater's current causes. Change, for every hot stage from now on: the cooling sweep starts at 330 MHz
(`COOL_FROM_MHZ`; its sanity steps are those of the stage's own up-sweep), skipped when the stage's up-sweep had no failure. The first hot run (full-grid cooling) is kept as a record and reported as such, not counted as a replicate of the new control. The new hot stage of `add128_h` is run again
for it (a second hot measurement of the same stage on the same bitstream, reported with the first). This amendment is the planner-visible reason the number of holds is larger than planned.
