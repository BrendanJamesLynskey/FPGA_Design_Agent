# Brief 297: is igmp_join's 4 % registered-boundary gain real, or one placement's luck?

Plain headline: **not separable. With three genuinely different placements of each variant of `igmp_join` (N_GROUPS 4) on the Nexys A7-100T, the base failed first at 325.0, 335.714 and 341.667 MHz and the registered variant (`reg_in`) at 330.0, 341.667 and 350.0 MHz, so the two ranges overlap (the lowest registered, 330.0 MHz, is below the highest base, 341.667 MHz). The 4.3 % gain brief 296 saw (350.0 against 335.714 MHz) is inside the 5 to 6 % spread of one variant's placements: the median over the three builds is 1.018 times higher for the registered variant, and the three matched pairs gave 1.015, 1.000 and 1.043.** The tool's Fmax ranges overlap as well (base 126.3 to 131.4 MHz, registered 130.0 to 135.0 MHz). All six builds have distinct placements by brief 284's fingerprint; one die at 31 C, one routing per bitstream, JTAG SRAM loads only.

Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), Vivado 2026.1. Written first in [PREREG.md](PREREG.md) (committed and pushed before any build; no amendment).

## Setup

- The harness is brief 296's, unchanged ([designs/b296_nexys_regpair](../../designs/b296_nexys_regpair/README.md); no new design folder): test clock from an MMCM reconfigured at run time over its DRP port, the clock actually produced counted on the board at every step, a signature and three sub-signatures of the block's outputs compared with the simulation of the same RTL ([reference.json](../296_nexys_registered_margin/reference.json) of brief 296), 2^20 clocks per run. The grid (91 clocks, 100 to 464 MHz), the rule (a run fails if `done` is not seen or a signature, the word count or a sub-signature differs) and the sweep (up-sweep with 5 runs per step, stopped two steps after the first all-fail step, then a down-sweep; 3 fresh loads per bitstream) are brief 296's. No switch is read.
- Block: `igmp_join` N_GROUPS 4, `base` and `reg_in`, built at brief 296's build clock for this pair, 134.286 MHz (target 7.447 ns), the same for all six builds.
- **Placements** differ by the flow's own `timing_margin_ns` (`build.yaml`; brief 20 part B): an implementation-only setup margin on the design clocks that is taken off before routing, so the reported WNS and the tool Fmax are without it. The flow has no placer-directive or seed setting, and a different build clock would not have been 296's. The three settings were fixed first: 0 (the default), 0.10 and 0.20 ns; a replacement list (0.05, 0.15, 0.30, 0.40, 0.50) was written for a duplicate fingerprint and was not needed. Both variants get the same setting.
- A fingerprint is the cell hash after `place_design` and `phys_opt_design` and the routing hash after `route_design` of `flow/placement_id.py` (brief 284), read from each build's `placement_id.json`. Brief 296's builds were not reused: they recorded no fingerprint, so their settings could not be shown reproduced; their figures are context only.
- Tool Fmax is 1000 / (T - WNS) of the test clock in the post-route timing summary, slow corner, T = 7.447 ns. The first failure of a build is the median over its 3 loads of the lowest clock of the up-sweep at which any of 5 runs failed.

## Measured

From [records/summary.json](records/summary.json) (made by `summarise.py` from [records/builds.json](records/builds.json) and [records/board](records/board)).

| Build | Variant | Placement (margin, ns) | Placement hash after routing (first 12) | Routing hash (first 12) | Routed WNS (ns) | Tool Fmax (MHz) | Last clean (MHz) | First failure (MHz) | All fail (MHz) | First failure / tool Fmax | Worst setup path |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `igmp_base_p1` | `base` | p1 (0) | `c9e1a12f68f8` | `c28ac5e282aa` | -0.162 | 131.4 | 320.0 | 325.0 (3 loads) | 325.0, 330.0, 330.0 | 2.473 | generator ROM to the IP-checksum accumulator (`fsel_reg` to `ip_acc`), 15 levels |
| `igmp_base_p2` | `base` | p2 (0.10) | `f873555bde93` | `a90fe71734ef` | -0.423 | 127.1 | 335.714 | 341.667 (3 loads) | 341.667 (3 loads) | 2.689 | the same path, 17 levels |
| `igmp_base_p3` | `base` | p3 (0.20) | `70d2251b317d` | `7545db65a39f` | -0.471 | 126.3 | 330.0 | 335.714 (3 loads) | 335.714 (3 loads) | 2.658 | generator ROM to the IGMP-checksum accumulator (`fsel_reg` to `ig_acc`), 16 levels |
| `igmp_reg_p1` | `reg_in` | p1 (0) | `f1076a79d50c` | `e77e72a94e1f` | -0.247 | 130.0 | 325.0 | 330.0 (3 loads) | 330.0 (3 loads) | 2.539 | the block's random-delay multiplier (`q_mrt_r` to `rq`), 9 levels |
| `igmp_reg_p2` | `reg_in` | p2 (0.10) | `4b1b69994abd` | `c028573ac307` | +0.039 | 135.0 | 335.714 | 341.667 (3 loads) | 341.667 (3 loads) | 2.531 | inside the block (`lfsr` to `rq`), 11 levels |
| `igmp_reg_p3` | `reg_in` | p3 (0.20) | `90adfc0fdb00` | `21f2c366bb62` | +0.025 | 134.7 | 341.667 (2 loads), 350.0 (1 load) | 350.0 (2 loads), 355.556 (1 load) | 355.556 (3 loads) | 2.639 | inside the block (`lfsr` to `rq`), 10 levels |

Ranges and the decision (the rule of [PREREG.md](PREREG.md): "seen beyond placement" if the lowest registered build's first failure is above the highest base build's, otherwise "not separable"):

| Measure | `base` (3 builds) | `reg_in` (3 builds) | Reading |
|---|---|---|---|
| Board first failure, builds' medians (MHz) | 325.0 to 341.667 (spread 5.1 %) | 330.0 to 350.0 (spread 6.1 %) | lowest registered 330.0 is not above highest base 341.667: **not separable** |
| Board all-fail, builds' medians (MHz) | 330.0 to 341.667 | 330.0 to 355.556 | overlap |
| Tool Fmax (MHz) | 126.3 to 131.4 | 130.0 to 135.0 | overlap (same rule applied to the tool's figures): not separable |
| Median of the three builds' first failures (MHz) | 335.714 | 341.667 | ratio 1.018 |

Matched pairs (same margin, so the same build settings):

| Pair | Tool ratio (`reg_in` / `base`) | Board ratio, first failure | Class of tool / of board (296's classes: gain at 1.03 or more, loss at 0.97 or less) |
|---|---|---|---|
| p1 (margin 0) | 0.989 | 1.015 | none / none |
| p2 (0.10) | 1.062 | 1.000 | gain / none |
| p3 (0.20) | 1.067 | 1.043 | gain / gain |
| (296's one pair, context) | 1.041 | 1.043 | gain / gain |

## Readings

- **The 4.3 % of brief 296 is one of the values a placement can give.** Its figures (335.714 for the base, 350.0 for the registered variant) are both inside the ranges found here, and the pair p3 reproduces its ratio (1.043) with different bitstreams. Two of the three matched pairs show less (1.015 and 1.000). The brief-296 sentence that registering moved the failure clock of `igmp_join` 4.3 % up therefore holds for that placement and is not shown to hold for the variant.
- **A variant's own placements spread by 5.1 % (base) and 6.1 % (registered)** in board first failure, the 5 to 6 % that brief 293 gave for a single run, and a difference between variants of about 2 % (the medians) is smaller than that. The tool's Fmax moves 4.0 % across the base's three builds (126.3 to 131.4) and 3.8 % across the registered builds, and does not rank the placements: the base build with the lowest tool Fmax (p3, 126.3) failed higher on the board (335.714) than the one with the highest (p1, 131.4; 325.0), and the build with the highest tool Fmax of all (`igmp_reg_p2`, 135.0) failed at the same clock as the base p2 (341.667) whose tool Fmax was 127.1.
- **Why the pairs differ.** In all three base builds the worst setup path is the same harness-to-block path (the generator's frame ROM into the checksum accumulators) that `reg_in` removes, which is the cause brief 296 gave for the tool's 4 % gain; in the three registered builds the worst path is inside the block (the random-delay multiplier or the LFSR into it). The tool's ratio is high (1.062, 1.067) in the pairs where the registered variant closes timing at 134.286 MHz (p2, p3: WNS +0.039 and +0.025 ns) and below 1 in the pair where it does not (p1: -0.247 ns), so what the tool sees depends on the placement as well; the board's first failure moves by 4.3 % at most between pairs.
- **The failure is the same kind in all six builds.** Group 0 and 1 (transmit stream and events) first, as in brief 296, in every load; the failure is sharp (in 14 of 18 loads the first failing step is also the all-fail step; in the other four the all-fail step is one grid step higher: loads 2 and 3 of `igmp_base_p1` and loads 1 and 2 of `igmp_reg_p3`; no load had a failing step more than one step above its first). First failure over tool Fmax is 2.47 to 2.69 in the six builds, inside the 2.2 to 2.8 written first.
- **Expectations written first** (PREREG): the spread within a variant of 3 to 6 % (measured 5.1 and 6.1 %) and overlap more likely than not (it overlapped); the registered tool Fmax at or above the base's in most pairs (2 of 3: p2, p3; p1 was 0.989 and so the margin did move which path is worst in one build, as expected).
- **Conditions.** XADC die temperature 30.95 to 32.31 C at every step of every load, VCCINT 1.0049 to 1.0071 V; nothing near the 85 C stop. Every build's flow gates passed except `setup` for the four builds whose WNS is negative (the clock is above the tool's Fmax for these builds, as in briefs 294 and 296); `igmp_reg_p2` and `igmp_reg_p3` pass all gates.

## Records

- [PREREG.md](PREREG.md): the pre-registration (no amendment).
- [builds.py](builds.py) (the six builds, the placement settings and the replacement list), [build_all.sh](build_all.sh) (builds in one heavy slot), [board_hold.sh](board_hold.sh) (one board hold, three loads, under the board lock), [collect.py](collect.py) and [summarise.py](summarise.py) make [records/builds.json](records/builds.json), [records/summary.json](records/summary.json) and [records/summary.md](records/summary.md).
- [records/board](records/board): the board results (copies of `results/board_v2/<build>.json`: every step of every load, each run's signature, word count, sub-signatures and the XADC readings). [records/builds](records/builds): each build's timing summary, worst path, power, utilisation, gates, manifest and `placement_id.json` (the fingerprint).
- Bitstreams are not committed; their SHA-256 and build IDs are in `records/builds.json`. Each build's Vivado peak (anonymous memory of the scope) was 2.3 GiB; the slot was declared at 4G.
- The board was left with the `igmp_reg_p3` bitstream loaded in SRAM (the last load of the last hold); nothing was written to flash.

## Known gaps and limits

- Three placements per variant; one block pair, one die, one board, one temperature (31 C); one routing per bitstream and a grid 1.5 % wide (the first-failure figures are grid steps: the spread of 5 to 6 % is 3 to 4 steps).
- The placements differ by an implementation margin, not a seed: the flow has no placer seed or directive setting. A margin changes what the placer and `phys_opt_design` optimise towards (it makes the tool work harder for a better WNS), so the three placements are a deliberate family, not independent draws, and they may not show the whole spread of a variant (a different lever could give a wider or a narrower one). The two ranges overlap for these three placements; that three placements overlap does not show that a much larger set would, and a "not separable" result does not show there is no gain, only that this test cannot see one of 2 to 4 %.
- Both variants get the same margin, so the pairs are matched in setting, not in placement; the matched-pair ratios are three samples of a difference of two random values.
- The decision uses the first failure of the stimulus on this die; the stimulus does not exercise every path every clock (brief 296's limits apply: the checksum accumulators run on 42 of every 48 clocks, the group compare at frame end, the timers every 64 clocks). It cannot say a path outside the stimulus is faster.
- Brief 296's two builds are not in the decision (no fingerprint recorded, so not shown reproduced); had they been pooled, base would span 325.0 to 341.667 and registered 330.0 to 350.0 unchanged, because both of 296's figures lie inside the ranges found here.
- The boundary stand-in is logic in the same die (brief 296). XADC readings are at step start and end only. A signature names the group of outputs that went wrong, not the bit or the path.

## Reproduce

Each step needs the one before it; the board steps need the board lock and run for about 10 minutes each. The bench for `designs/b296_nexys_regpair` and the reference signatures are brief 296's.

```
python3 results/297_regpair_placement_spread/builds.py gen          # writes designs/b297_pt_<id>/ (git-ignored)
results/297_regpair_placement_spread/build_all.sh igmp_base_p1 igmp_reg_p1 igmp_base_p2 igmp_reg_p2 igmp_base_p3 igmp_reg_p3   # heavy slot, about 5 minutes each
results/297_regpair_placement_spread/board_hold.sh igmp_base_p1 3    # board lock, JTAG SRAM only; likewise for each of the six builds
python3 results/297_regpair_placement_spread/collect.py && python3 results/297_regpair_placement_spread/summarise.py
```
