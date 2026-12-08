# Brief 296: does registering a block's boundary move its failure clock on the board, as the tool says it should?

Plain headline: **on the Nexys A7 the registered variant of `arp_responder` failed at the same clock as its base (428.571 MHz in all six loads, ratio 1.000), where the tool's Fmax for the two builds had the registered one 4.3 % lower (ratio 0.957) and the library's characterisation had it 23.8 % higher; for `igmp_join` the registered variant failed 4.3 % higher (335.714 MHz base, 350.0 MHz registered, in all three loads of each), as the tool's ratio for the two builds (1.041) said, where the library's characterisation had no change. So the board followed the tool's ranking in one pair of two (`igmp_join`) and not in the other (`arp_responder`: a difference of 4.3 % on the tool's side, inside the single-run spread, none on the board), and it agreed with neither of the library's boundary-budget figures, because in this harness the boundary path was the worst path in only one build (`igmp_join` base).** The board's first-failure clock was 2.23 to 2.58 times the tool's Fmax in all four bitstreams, the range brief 294 found (2.03 to above 2.49). One die at 31 C, one routing per bitstream, JTAG SRAM loads only.

Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), Vivado 2026.1. The pairs, stimulus, grid, failure rule, classes and expected ranges were written first in [PREREG.md](PREREG.md) (committed before any build); three amendments, each said so, are at its end.

## Setup

- Two pairs of brief 286's registered-boundary variants, chosen by a rule before any build: of the Artix-7 pairs whose registered char Fmax is at most 200 MHz, the largest tool gain (`arp_responder` CACHE_N 4, `base` and `reg_in`: 126.0 and 156.0 MHz in the char flow, +23.8 %) and the smallest (`igmp_join` N_GROUPS 4, `base` and `reg_in`: 128.3 and 128.3 MHz, +0.0 %).
- A harness ([designs/b296_nexys_regpair](../../designs/b296_nexys_regpair/README.md)) from brief 294's: the test clock is an MMCM that the host reconfigures at run time over its DRP port, so one bitstream serves a sweep; the clock actually produced is counted on the board at every step (within 0.5 % or the step is void); the XADC is read at the start and end of every step. The two circuits replace 294's: a generator drives the library block with a repeating frame stream (an ARP request or reply, or an IGMP query or report; `arp_responder` also gets a lookup every clock and a rare flush) through combinational logic with no output register, and every clock the block's outputs are folded into a signature and three sub-signatures (groups of outputs). The block is reset at the start of every run, so a run repeats. No switch is read. 2^20 clocks per run.
- Reference signatures are from simulation (Icarus Verilog) of the same RTL and seed, one per variant ([reference.json](reference.json)). There is no independent model: the stimulus and the block are both the RTL, so a matching signature shows the board repeating the simulation and nothing about the block being right.
- The grid is brief 294's (91 clocks from 100 to 464 MHz, at least 1.5 % apart). Per bitstream: three loads (a fresh SRAM load each); per load an up-sweep with 5 runs per step, stopped two steps after the first all-fail step, then a down-sweep to 100 MHz. A run fails if `done` is not seen, or the signature, the word count or a sub-signature differs from the reference.
- Tool Fmax is 1000 / (T - WNS) of the test clock in the post-route timing summary, slow corner, T the build's own target. All four first builds had a 200 MHz target; pair B's two builds had routed WNS below -1.50 ns, so, by the pre-registered second-build rule, pair B was rebuilt at 134.286 MHz (the grid clock nearest the geometric mean of the two estimates) and the rebuilt pair is the result (amendments 1 to 3). Both variants of a pair always share a target.

## Measured

From [records/summary.json](records/summary.json) (made by `summarise.py` from [records/builds.json](records/builds.json) and [records/board](records/board)).

| Build | Variant | Target (MHz) | Routed WNS (ns) | Tool Fmax (MHz) | Last clean (MHz) | First failure (MHz) | All fail (MHz) | First failure / tool Fmax | Failing group at the first failure |
|---|---|---|---|---|---|---|---|---|---|
| `arp_base_a` | arp_responder `base` | 200 | -0.197 | 192.4 | 421.429 | 428.571 (3 loads) | 428.571 (3 loads) | 2.227 | 0 (transmit stream) |
| `arp_reg_a` | arp_responder `reg_in` | 200 | -0.430 | 184.2 | 421.429 | 428.571 (3 loads) | 428.571 (2 loads), 435.714 (1 load) | 2.327 | 0 (transmit stream) |
| `igmp_base_b` | igmp_join `base` | 134.286 | -0.225 | 130.3 | 330.0 | 335.714 (3 loads) | 335.714 (3 loads) | 2.576 | 0 and 1 (transmit stream, events) |
| `igmp_reg_b` | igmp_join `reg_in` | 134.286 | +0.079 | 135.7 | 341.667 | 350.0 (3 loads) | 350.0 (3 loads) | 2.579 | 0 and 1 (transmit stream, events) |
| `igmp_base_a` | igmp_join `base`, first build | 200 | -2.628 | 131.1 | not run | not run | not run | not run | not run |
| `igmp_reg_a` | igmp_join `reg_in`, first build | 200 | -2.280 | 137.4 | not run | not run | not run | not run | not run |

Per pair (the pre-registered measure: the registered variant over the base):

| Pair | Char flow (brief 286) | Tool, this harness | Board, first failure | Board, all fail | Class of tool / of board | Tool's ranking seen on the board |
|---|---|---|---|---|---|---|
| A `arp_responder` CACHE_N 4 | 156.0 / 126.0 = 1.238 | 184.2 / 192.4 = 0.957 | 428.571 / 428.571 = 1.000 | 1.000 | loss / none | **no** (the classes differ; the board ratio is 0.043 from the tool's, inside the 0.10 magnitude check) |
| B `igmp_join` N_GROUPS 4 | 128.3 / 128.3 = 1.000 | 135.7 / 130.3 = 1.041 (first pair at 200 MHz: 137.4 / 131.1 = 1.048) | 350.0 / 335.714 = 1.043 | 1.043 | gain / gain | **yes** (and within 0.10) |

Classes are the pre-registered ones: "gain" at 1.03 or more, "loss" at 0.97 or less, else "none". Down-sweeps: the highest clean clock on the way down was the up-sweep's last clean clock in every load (no hysteresis at this resolution).

## Readings

- **The expectation was missed for pair A, hit for pair B.** Written first: tool ratio of A 1.00 to 1.30 (measured 0.957), of B 0.95 to 1.05 (1.041); board ratio of A a gain of 1.05 to 1.35 (1.000), of B within 5 % (1.043); board first failure 1.8 to 2.6 times the tool's Fmax in each build (2.23, 2.33, 2.58, 2.58, all inside, the last two at the top). The point of missing is explained below, not argued away.
- **Why the char flow's +23.8 % did not appear.** The char flow times a port with a quarter-period input delay, and registering the port removes that path. In this harness the generator is on the same die and its logic is combinational but short; in both `arp_responder` builds the worst path starts at a register inside the block (the cache entry, or the registered lookup address) and runs through the address compare to the holdoff counter's reset ([records/paths](records/paths): the 20 worst endpoints of each are all `ho_t`), so the registered variant cannot gain from registering the port, and its own path is a few hundredths of a nanosecond longer by placement. The board's two bitstreams failed at the same step in all six loads.
- **Why pair B shows a gain although the char flow shows none.** In `igmp_base_b` the worst path is from the generator's frame ROM (`fsel_reg`) into the block's IP and IGMP checksum accumulators (`ig_acc`, `ip_acc`, 14 to 16 levels): a harness-to-block path that registering the receive stream removes. In `igmp_reg_b` the worst path is the block's random-delay multiplier (`q_mrt_r` to `rq`), which is also the worst path of both 200 MHz builds. So the +4.1 % of the tool is the difference between a path through the boundary and the next-worst path inside the block, and the board's +4.3 % follows. At the 200 MHz target (the first pair) the tool ratio was 1.048 with the multiplier as the worst path in both, so the size of this gain depends on the target and on the placement of one run (brief 293: a single run is good to 5 or 6 %).
- **What failed first.** In both `arp_responder` bitstreams, group 0 (the transmit stream: the bytes and flags of the frames the block sends) at 428.571 MHz, group 1 (the lookup result) joining one or two steps higher (435.714 to 442.857 MHz); both `igmp_join` bitstreams, groups 0 and 1 (transmit stream and events) at the first failing step. The tool's worst paths end at `ho_t` (holdoff timer reset, which gates the block's own ARP requests) and at the checksum and random-delay registers (which decide whether a query is recognised and when a report is sent), all of which can change the transmit stream; that is consistent with the board's failing group, not shown by it (a signature names the group of outputs that went wrong, not the path).
- **The failure is sharp.** In 11 of 12 loads the first failing step is also the all-fail step (5 of 5 runs failing), the last clean step is one grid step below, and no run hung at a first failing step. The one exception is `arp_reg_a` load 1 (all fail at 435.714 MHz, one step above its first failure).
- **Conditions.** XADC die temperature 30.2 to 31.0 C at every step of every load, VCCINT 1.005 to 1.007 V; nothing near the 85 C stop, all inside the Artix-7 -1 recommended operating conditions. `report_power` of the builds: 0.239 to 0.246 W, junction 44.3 to 44.5 C. The conditions are read at the start and end of each step, not during a run.
- **Flow gates.** The three builds whose clock is above their tool Fmax fail the flow's `setup` gate (as intended and as in brief 294); `igmp_reg_b` meets it (+0.079 ns) and passes every gate; every other gate of every build passed.

## The in-harness closure gap of `adc_histogram` (backlog item (oooooo)), from records, no new run

Question: why did the quoted clock of `adc_histogram` (dist_ram, SAMP_W 12, BIN_W 6, CNT_W 16: 181.4 MHz, char row of 4.0 ns with WNS -1.514 ns) not close inside brief 293's harness (the quote's own clock, 180 MHz, had routed WNS -0.281 ns, 5.6 % below the quote by `1000 / (T - WNS)`)? From [records/adc_gap.json](records/adc_gap.json) (made by `gap_analysis.py` from the char row and brief 293's build records):

| Point | Target (ns) | WNS (ns) | Fmax estimate (MHz) | Against quote | Effective period (ns) | Gap to the quoted period (5.513 ns) | Clock uncertainty + skew | Rest (placement and routing) | Data path: logic + route (ns) |
|---|---|---|---|---|---|---|---|---|---|
| c | 5.556 | -0.281 | 171.3 | -5.6 % | 5.837 | 0.324 | 0.112 | 0.212 | 2.177 + 2.822 |
| f | 6.0 | 0.044 | 167.9 | -7.4 % | 5.956 | 0.443 | 0.105 | 0.338 | 2.287 + 3.233 |
| s | 5.0 | -0.638 | 177.4 | -2.2 % | 5.638 | 0.125 | 0.175 | -0.05 | 2.147 + 2.59 |
| x | 3.333 | -2.268 | 178.5 | -1.6 % | 5.601 | 0.088 | 0.08 | 0.008 | 1.076 + 4.114 |
| y | 2.5 | -3.247 | 174.0 | -4.1 % | 5.747 | 0.234 | 0.162 | 0.072 | 2.129 + 2.731 |

- **Which path.** The same one in every build: from `d1_reg` (or `bw_reg`) through the counter's carry chain to the bin RAM's write data (`g_dist.mem_reg`), 8 logic levels with 4 CARRY4, register to register inside the block. It is not a port path in the harness, and it was not one in the char flow: the char row's `worst_path_port` is `none`.
- **What the char flow's boundary budget assumed, and what it did.** The budget is a quarter of the period (`FDA_OOC_IO_DELAY_FRAC` 0.25, so 1.0 ns at 4.0 ns) on every port, relative to the clock's insertion. It did not touch this row: the Fmax before the boundary was timed (`before_boundary`) was 181.7 MHz against 181.4 MHz after (-0.17 %). So the budget is not the reason for the gap, and the harness's boundary (flip-flops driving the block, as brief 293 says) is not either.
- **What the harness gives the path that the char flow does not show.** The harness clocks the block from an MMCM and a global buffer, so the tool adds the MMCM's jitter and phase error as clock uncertainty (0.056 to 0.074 ns) and a clock-path skew (0.022 to 0.106 ns in magnitude): 0.08 to 0.175 ns, 1.5 to 3.2 % of the period, which is part of the gap in every build. The char flow's own figures are not stored in the row, so how much of this it carries is not shown here (an out-of-context run with the clock on a port has no MMCM). The rest of the gap, -0.05 to +0.34 ns, is the data path itself: its route delay was 2.59 to 4.11 ns in the five builds (the logic delay 1.08 to 2.29 ns), so the placement of one run, which brief 293 put at 5 to 6 % of Fmax. The two numbers together account for the gap at the quoted clock (0.324 ns = 0.112 clock-related + 0.212 placement and routing).
- **For ticket (cccccc), a per-entry boundary budget.** One fraction (0.25) is applied to every entry. For this row it changes the figure by -0.17 %, and for `arp_responder` CACHE_N 4 base it changes it by 16.7 % (151.2 MHz before the boundary was timed, 126.0 after, the row brief 286 started from). A per-entry budget, stated in the entry's `ip.yaml` as the input and output delay the entry's usual neighbour gives it, would (1) leave rows whose worst path is register to register unchanged, as this one is, (2) let a block whose ports are normally driven by a register (the harness case, and the case the first builds here exercise) quote a figure without the quarter-period charge, and (3) let a registered variant's gain be quoted against the boundary it was built for, which is where brief 286's +23.8 % comes from and where this test's board result for `arp_responder` shows no gain. It would not remove the 5 to 6 % spread of one run, and the char flow is unchanged by this brief.

## Records

- [PREREG.md](PREREG.md): the pre-registration and its three amendments.
- [reference.json](reference.json) and [reference.py](reference.py): the simulation signatures and sub-signatures of the four variants (Icarus Verilog).
- [points.py](points.py) (the grid, as brief 294), [builds.py](builds.py) (the six builds and the pairs), [build_all.sh](build_all.sh) (builds in one heavy slot), [board_hold.sh](board_hold.sh) (one board hold, three loads, under the board lock), [collect.py](collect.py) and [summarise.py](summarise.py) make [records/builds.json](records/builds.json), [records/summary.json](records/summary.json) and [records/summary.md](records/summary.md).
- [records/board](records/board): the board results (copies of `results/board_v2/<build>.json`: every step of every load, each run's signature, word count, sub-signatures and the XADC readings). [records/builds](records/builds): each build's timing summary, worst path, power, utilisation, gates and manifest.
- [paths.tcl](paths.tcl), [paths.sh](paths.sh) and [records/paths](records/paths): the 60 worst setup endpoints of each swept build, from the routed checkpoint (analysis only, no new run of the design).
- [gap_analysis.py](gap_analysis.py) and [records/adc_gap.json](records/adc_gap.json): the (oooooo) analysis.
- Bitstreams are not committed; their SHA-256 and build IDs are in `records/builds.json`. Each build's Vivado peak (anonymous memory of the scope) was 2.3 GiB; the slot was declared at 4G.
- The board was left with the `igmp_reg_b` bitstream loaded in SRAM (the last load of the last hold); nothing was written to flash.

## Known gaps and limits

- Two pairs, one block each; one die, one board, one temperature (31 C); one routing per bitstream and a 1.5 % grid. A first-failure clock is the first wrong answer of this stimulus on this die, not a safe clock.
- **The stimulus does not exercise every worst path every clock.** `arp_responder`: the lookup comparison toggles every clock, the frame-end verdict acts once per 48 clocks. `igmp_join`: the checksum accumulators run on every byte of a frame (42 of every 48 clocks), the group compare at frame end, the timers on a tick (every 64 clocks). The tool's worst endpoints (`ho_t`, `ig_acc`, `ip_acc`, `rq`) are reached by the stimulus (the sub-signatures differ at failure and the stimulus counters show frames, events and lookup hits), but whether the very worst path toggled in the failing cycle is not known.
- **Pair B's gain is one run's difference.** Its two builds differ in which path is worst (the checksum path through the harness's ROM in the base, the block's multiplier in the registered build); the 4.1 % and 4.3 % are single-run figures with a 5 to 6 % spread behind them, so the agreement of the tool and the board for B may be partly the board seeing the same placement difference, which is what the test asks, and it is not a measure of what registering does on average.
- The boundary stand-in is logic in the same die. A real board pin, a real MAC in front of the block, or a block in another clock domain are not tested; the char flow's quarter-period charge is therefore neither confirmed nor refuted for a real port.
- The first pair of builds for B (200 MHz, WNS -2.6 and -2.3 ns) was not swept; its tool figures are in the records only.
- XADC readings are at step start and end, not during a run, and cannot see droop at the nanosecond scale.
- A signature names the group of outputs that went wrong, not the bit or the path.
- `SIM_ASSERT_CHK(1)` is set on every XPM crossing in the tracked RTL before the builds (the lint and CI gates were run before every push); the harness has a seeded fault in the wrappers for the bench (`FAULT`, default 0), which is not in any build.
- The char rows of 286 used the entries' default HOLDOFF, TICK_CLKS and UNSOL_TICKS; these builds set HOLDOFF 8, TICK_CLKS 64 and UNSOL_TICKS 4 so that timers and replies act within a run. The tool's worst paths named above are paths the char flow does not show as the worst for these entries, so the char rows and these rows are not the same experiment.

## Reproduce

Each step needs the one before it; the board steps need the board lock and run for about 11 minutes each.

```
python3 results/296_nexys_registered_margin/reference.py            # simulation signatures (about 8 minutes, no slot)
python3 designs/b296_nexys_regpair/gen_igmp_frames.py --check        # the frame ROM is current
python3 results/296_nexys_registered_margin/builds.py gen            # writes designs/b296_pt_<id>/ (git-ignored)
results/296_nexys_registered_margin/build_all.sh arp_base_a arp_reg_a igmp_base_a igmp_reg_a igmp_base_b igmp_reg_b   # heavy slot, about 5 minutes each
results/296_nexys_registered_margin/board_hold.sh arp_base_a 3       # board lock, JTAG SRAM only, about 11 minutes
results/296_nexys_registered_margin/board_hold.sh arp_reg_a 3
results/296_nexys_registered_margin/board_hold.sh igmp_base_b 3
results/296_nexys_registered_margin/board_hold.sh igmp_reg_b 3
python3 results/296_nexys_registered_margin/collect.py && python3 results/296_nexys_registered_margin/summarise.py
results/296_nexys_registered_margin/paths.sh arp_base_a arp_reg_a igmp_base_b igmp_reg_b      # heavy slot, analysis only
python3 results/296_nexys_registered_margin/gap_analysis.py
```
