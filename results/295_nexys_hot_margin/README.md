# Brief 295: does the board's failure clock move with die temperature, and does a hot die make adc_histogram fail?

Plain headline: **with an on-chip heater on, the 128-bit carry chain's first failure moved from 377.778 MHz (heater off, die 32 C) to 358.333 MHz (heater at 42 C) and 350.0 MHz (heater full, die 49 C), a fall of 7.4 %, and the same hot sweep repeated gave 350.0 MHz again. The library's `adc_histogram`, which never failed in brief 294, now failed: at 450.0 MHz with the die at 42 C and at 442.857 MHz at 49 C (heater off: clean to 457.143 MHz). What moved the failure clock is the heater being on, and the cause is not yet separated into die temperature and supply voltage: the heater's current pulls VCCINT from 1.006 V down to 0.989 V, and in the control run that follows each hot sweep (heater switched off, die still at 37 to 39 C where the failures are) VCCINT returned to 1.006 V and the failure clock returned to its ambient value, 377.778 MHz for the adder and no failure for `adc_histogram`. So a die 5 to 7 C above ambient shows no fall within a grid step, and the 7.4 % fall at 49 C goes with the 16 mV of supply sag. The temperature slope the brief asked for is therefore not established; what is established is that the failure clock is far more sensitive to the core supply (about 1.7 MHz per mV for the adder) than the tool's single figure suggests.** The model that did the work is Claude Sonnet 5.5; no model produced a score.

Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), Vivado 2026.1, JTAG SRAM loads only. The heater, temperatures, settle rule, grids, controls and expected shift were written first in [PREREG.md](PREREG.md) (committed before any build); four amendments, each said so, are at its end. The expectations in it were missed (see "Against the pre-registration").

## Setup

- The harness is brief 294's ([designs/b294_nexys_margin](../../designs/b294_nexys_margin/README.md): the test clock is an MMCM reconfigured at run time over its DRP port, the clock is counted on the board at every step, a step is void if it is more than 0.5 % off, 5 runs per step, the failure rule) with an on-chip heater added
  ([designs/b295_nexys_hot](../../designs/b295_nexys_hot/README.md)): 16 banks of 832 flip-flops (13,312) that change state on every edge of a fixed 400 MHz clock (a second MMCM), each bank behind its own clock-enable buffer so that an off bank has no clock; the host switches banks on one at a time.
  Safeguards in the RTL: no bank runs without an XADC temperature reading; the heater latches off at an XADC reading of 80 C; it switches off by itself 5 s after the host's last write. The host stops and switches the heater off at 75 C and rewrites the register at least every second.
- Power: `report_power` with all banks on at a 100 % toggle rate gave 1.755 W (adder build) and 1.730 W (`adc_histogram` build) in total, junction 71.9 C and 71.5 C at the board's 40 C ambient environment, so the flow's `power_ok` (2.0 W, 85 C) passed for both. A larger heater did not fit: 1024 flip-flops per bank gave 2.074 W (over the limit), and 2048 did not synthesise in the 4 GB cap (amendments 1 and 2).
- Placement: the heater's flip-flops are in a pblock over clock regions X0Y0 to X1Y1; the placer put the circuit under test in X0Y2 (all of `adc_histogram`; 2727 of the adder's 3067 cells, 309 in X0Y1, 31 in X1Y2), above the heater's rows, with 386 (adder build) and 336 (`adc_histogram` build) of the heater's cells in X0Y2 and X1Y2 ([records/placement_add128_h.txt](records/placement_add128_h.txt), [records/placement_adcd_h.txt](records/placement_adcd_h.txt)). So the circuit is mostly, not entirely, in a different clock region from the heater.
- Stages: `amb` (heater off), `mid` (the host holds the bank count that keeps the die near 42 C: 10 banks for the adder, 9 for `adc_histogram`) and `hot` (all 16 banks; the die settled at 49 C, so the 50 C to 65 C of the brief was not reached: the power gate caps the heater). Settle rule: die temperature spread of 1 C or less over 60 s, read every 5 s. Each stage is an up-sweep from a fresh SRAM load; the hot stage adds a down-sweep and a heater-off control (the up-sweep repeated at once from 330 MHz while the die cools, amendment 4).
- Grid: the three lowest steps of brief 294's grid (the sanity steps), then every clock the MMCM reaches from 300 to 420 MHz for the adder (72 points, steps of 0.3 to 2 %, 0.3 to 0.9 % from 360 to 390 MHz) and brief 294's 1.5 % grid from 300 to 464 MHz for `adc_histogram` (26 points, top 457.143 MHz).

## Measured

From [records/summary.json](records/summary.json) and [records/summary.md](records/summary.md) (made by `summarise.py` from [records/builds.json](records/builds.json) and the board records in [records/board](records/board)). Tool Fmax is 1000 / (T - WNS) of the build's test clock: 181.0 MHz for the adder build (WNS -1.526 ns at 250 MHz) and 168.1 MHz for the `adc_histogram` build (WNS -0.948 ns at 200 MHz); brief 294's adder routing gave 187.6 MHz, so the tool figure differs between routings (this build's ratios are against its own).

| Circuit | Stage | Heater banks | Die temperature over the sweep (C) | VCCINT (V) | Last clean (MHz) | First failure (MHz) | All fail (MHz) | First failure / tool Fmax |
|---|---|---|---|---|---|---|---|---|
| adder | ambient | 0 | 31.55 to 32.24 | 1.0048 to 1.0067 | 375.0 | 377.778 | 377.778 | 2.087 |
| adder | mid | 10 | 42.11 to 43.22 | 0.9951 to 0.9966 | 357.143 | 358.333 | 358.333 | 1.98 |
| adder | hot, load 1 | 16 | 48.44 to 49.55 | 0.9890 to 0.9902 | 346.667 | 350.0 | 350.0 | 1.934 |
| adder | hot, load 2 | 16 | 48.71 to 49.69 | 0.9891 to 0.9902 | 346.667 | 350.0 | 350.0 | 1.934 |
| `adc_histogram` | ambient | 0 | 31.18 to 31.90 | 1.0050 to 1.0068 | 457.143 (top) | none | none | at least 2.719 |
| `adc_histogram` | mid | 9 | 42.13 to 42.69 | 0.9965 to 0.9976 | 442.857 | 450.0 | 457.143 | 2.677 |
| `adc_histogram` | hot, load 1 | 16 | 49.04 to 49.69 | 0.9894 to 0.9905 | 435.714 | 442.857 | 442.857 | 2.634 |
| `adc_histogram` | hot, load 2 | 16 | 49.02 to 49.81 | 0.9895 to 0.9902 | 435.714 | 442.857 | 442.857 | 2.634 |

Heater-off control after each hot stage (the heater is switched off, the up-sweep restarts at 330 MHz, the die cools from 49 C in about a minute; the first hot load of the adder used the full grid from 100 MHz, before amendment 4):

| Circuit | Die temperature at the steps (C) | VCCINT (V) | Last clean (MHz) | First failure (MHz) | All fail (MHz) |
|---|---|---|---|---|---|
| adder, load 1 (full grid) | 34.97 to 48.9 | 1.0050 to 1.0067 | 375.0 | 377.778 (die 35.1 C there) | 378.571 |
| adder, load 2 | 36.54 to 48.96 | 1.0048 to 1.0066 | 375.0 | 377.778 (die 36.8 there) | 378.571 |
| `adc_histogram`, load 1 | 37.44 to 49.06 | 1.0059 to 1.0067 | 457.143 (top) | none | none |
| `adc_histogram`, load 2 | 37.74 to 49.15 | 1.0058 to 1.0067 | 457.143 (top) | none | none |

Readings:

- **The failure clock falls with the heater on**: adder 377.778 to 358.333 to 350.0 MHz (-5.1 % at 42 C, -7.4 % at 49 C); `adc_histogram` from "no failure to 457.143 MHz" to 450.0 and 442.857 MHz (its first measured limit: at least -3.1 % from the ambient lower bound at 49 C). The two hot loads of each circuit agree to the grid step, and the failing bit of the adder is bit 127, the end of the chain, as in brief 294.
- **The same bit pattern and the same signatures fail**: the adder's first failing step has error counts above zero and bit 127 wrong (the end of the chain, as in brief 294); for `adc_histogram` every failing run gives a different signature from the reference (word count 68 in every run), none hung.
- **The heater also pulls VCCINT down**, 1.0058 V (mean, heater off) to 0.9958 V (mid) to 0.9896 V (hot): 10 and 16 mV. Nothing in the XADC's slow readings shows the fast droop.
- **The control separates the heater from the die temperature only partly.** With the heater off VCCINT is back at 1.006 V within the first step and the die is still 5 to 7 C above the ambient die at the failing clocks (36.8 to 39 C at 350 to 377 MHz); there the failure clock is the ambient one, to the grid step, for both circuits. The die at 49 C was never swept at the failing clocks with the supply at 1.006 V. So the data show: (a) die temperature up to about 37 to 39 C does not move the failure clock by a grid step (0.5 to 0.7 %); (b) the 7.4 % fall at 49 C is the sum of an unknown die-temperature part, bounded only by what this does not show, and the supply sag, which alone is enough in size to explain it (the adder's failure clock moves by about 1.7 MHz per mV of VCCINT between the three points, 4.5 % per 10 mV).
- **Against the tool's figure**: the adder still ran at 1.934 times the tool Fmax of its build at 49 C and 0.989 V, and `adc_histogram` at 2.634 times. The hot die and the sagged supply are still far from the tool's slow corner (0.95 V, 85 C).
- **Settling**: the heater reached its steady die temperature in about two minutes; each hot and mid point was settled by the rule (spread 0.73 to 0.95 C, but a drift of 0.7 to 0.96 C per minute at the moment the rule was met), the die kept rising by about 1 C over the sweeps (ranges above). The ambient point could not be cooled to the 31 C cap (the die sat near 32 C for the 5 minute wait), so the ambient sweeps ran at that temperature.
- **Reproduces brief 294**: brief 294 measured the adder's first failure at 381.25 MHz at 29 C for a different routing (tool Fmax 187.6 MHz); this routing gives 377.778 MHz at 32 C (181.0 MHz), the same within one or two grid steps. `adc_histogram` is clean to 457.143 MHz at ambient again (brief 294, three loads).

## Against the pre-registration

- Expected for the adder: a fall of 1 to 4 % at the hot point, about half at mid, and the heater-off cooling sweep within one step of the hot value. Measured: 7.3 % and 5.2 %, and the cooling sweep returned to the ambient value. Outside the range, and the basis (a pure delay effect of temperature) is contradicted by the control.
- Expected for `adc_histogram`: no failure to 457 MHz at any temperature. Measured: failure at 450.0 and 442.857 MHz (the pre-registered "if one occurs it is at 400 MHz or higher" holds).
- Expected hot die: 50 to 60 C; measured 49 C (the power gate allowed no more). Expected VCCINT sag: a few mV, not expected to matter; measured 10 to 16 mV, and it did.

## Records

- [PREREG.md](PREREG.md): the pre-registration and four amendments (1: smaller heater at 400 MHz after the 4 GB cap; 2: 832 bits per bank after the 2.07 W estimate; 3: an explicit global buffer on the board clock after the first 832-bit builds lost it; 4: the cooling control starts at 330 MHz after the first hot sweep).
- [points.py](points.py) (the grids), [builds.py](builds.py) (the two builds), [build_all.sh](build_all.sh) (builds in one heavy slot), [board_hold.sh](board_hold.sh) (one board hold under the board lock; `heater_off.py` switches the heater off in a second process before the lock is released),
  [collect.py](collect.py) and [summarise.py](summarise.py) make [records/builds.json](records/builds.json), [records/summary.json](records/summary.json) and [records/summary.md](records/summary.md); [placement.tcl](placement.tcl) made the placement records.
- [records/board](records/board): the board results, one file per load (every step, each run's signature, error count and wrong bits, the XADC readings, the settle log, the heater's read-back at the end). The first adder hot load is the full-grid control one.
- Reference signatures and the adder's Python model are brief 294's ([reference.json](../294_nexys_timing_margin/reference.json)); the RTL of the circuits is unchanged from 294.
- Bitstreams are not committed; their SHA-256 and build IDs are in `records/builds.json`. The board was left with `adcd_h` loaded, heater off (read back as 0 banks running), at 02:09 on 8 December.

## Known gaps and limits

- **Temperature and supply are confounded** (see the readings): the heater's current lowers VCCINT. The result is a statement about "heater on", a die at 42 to 49 C with VCCINT 10 to 16 mV low, not about a hot die at its nominal supply. The 5 to 7 C control does not reach 49 C.
- The hot die is hot on the die: the board, package and regulator are cooler than after hours of running, and the die cools to 37 C within a minute of the heater going off.
- The XADC is read at the start and end of each step, at 12.5 MHz sampling; it cannot see nanosecond droop of the supply. The VCCINT figures are averages.
- One die, one board, one routing per bitstream (brief 294's two routings of the same circuit differed by 3 % in tool Fmax); the adder's failure step is one grid step wide (0.3 to 0.7 % near 350 to 380 MHz).
- The heater's switching may add supply noise beyond the sag; the control separates only what survives switching the heater off.
- The ambient point sat at about 32 C, above the 31 C cap of the pre-registration; the stage waited its 5 minutes and swept.
- The placement-stage hold gate reports -1.4 ns on the heater's clock tree (a pre-route estimate); the routed hold slack is +0.009 ns on the heater's own flip-flops, and no heater flip-flop result is read.
- `adc_histogram` still has its stimulus that may not exercise its worst path every cycle; that it now fails does not locate the failing path.
- Not run: the three loads per stage of brief 294 (one load per stage and two for the hot stages); 65 C.
- The first hot load of the adder used the control as first registered (full grid; amendment 4 replaced it); both are reported.

## Reproduce

Each board step needs the build before it, and each board hold stays under 30 minutes with the heater read back off before the board lock is released.

```
python3 results/295_nexys_hot_margin/builds.py gen                    # writes designs/b295_pt_<id>/ (git-ignored)
results/295_nexys_hot_margin/build_all.sh add128_h adcd_h             # heavy slot, Vivado 2026.1, about 13 minutes each, 2.5 GB
results/295_nexys_hot_margin/board_hold.sh add128_h amb               # board lock, JTAG SRAM only, about 8 minutes
results/295_nexys_hot_margin/board_hold.sh add128_h mid
results/295_nexys_hot_margin/board_hold.sh add128_h hot               # B295_HOLD_S (default 1380 s) bounds a hold; the heater is off at the end of every hold
results/295_nexys_hot_margin/board_hold.sh adcd_h amb ; ... mid,hot
python3 results/295_nexys_hot_margin/collect.py && python3 results/295_nexys_hot_margin/summarise.py
python3 -m pytest -q designs/b295_nexys_hot/tests designs/b294_nexys_margin/tests
```
