# Brief 299: a placer setting in the flow, then six placements per variant of igmp_join

Plain headline: **not separable, and the sign is not even steady. With six distinct placements of each variant of `igmp_join` (N_GROUPS 4) on the Nexys A7-100T, the base first failed between 325.0 and 355.556 MHz (median 341.667) and the registered variant (`reg_in`) between 325.0 and 350.0 MHz (median 335.833), so the ranges overlap almost completely and the medians differ by 0.983 times, in the wrong direction for a gain (Mann-Whitney U = 12.5 of 36, exact two-sided p = 0.426, not below 0.05). The 4.3 % gain that brief 296 saw is one of the values a placement can give: of the six matched pairs, three show `reg_in` at 1.000 to 1.043 times the base and three at 0.914 to 1.000.** The tool's Fmax ranges overlap as well (base 126.3 to 131.4 MHz, registered 129.1 to 135.0 MHz; p = 0.143). The flow now has a documented placer setting (`place_directive` in `build.yaml`); Vivado 2026.1 has no placer seed. One die at 31 to 33 C, one routing per bitstream, JTAG SRAM loads only.

Part `xc7a100tcsg324-1` (Nexys A7-100T, speed grade -1), Vivado 2026.1. Written first in [PREREG.md](PREREG.md) (committed and pushed before any measuring build; no amendment).

## Part A: the flow setting

- **What Vivado 2026.1 has** (measured on the installed tool, `help place_design` and trials on this part): `place_design -directive <name>` and the options `-subdirective`, `-no_psip`, `-net_delay_weight`, `-no_timing_driven`. There is **no placer seed**: no `place_design` option, and none of the tool's `list_param` parameters names one. Nothing seed-like was added. `AggressiveExplore` is in the tool's help but this part refuses it ("not a recognized directive"). Accepted on this part: Default, Explore, RuntimeOptimized, Quick, ExtraNetDelay_high/_medium/_low, ExtraPostPlacementOpt, ExtraTimingOpt, EarlyBlockPlacement, AltSpreadLogic_high/_medium/_low, WLDrivenBlockPlacement (SSI_* names are accepted but only act on stacked-silicon parts).
- **The setting:** `build.yaml` key `place_directive` (one of the names above; anything else is refused by `flow/prepare.py` before Vivado starts). `flow/build.tcl` then calls `place_design -directive <name>`; without the key it calls the plain `place_design` as before and `inputs.tcl` has no new line. A build records it in `place_directive.txt`, in `gates.json` (`stages.post_route.place_directive`), in `prepare.json`, and in the build manifest (`settings.directives.place_design`); it is part of `inputs.tcl`, so it changes the build ID and the build-cache key. Agent sessions still refuse the key (`BUILD_YAML_KEYS` is unchanged). Datasheet-style text, with what a user could guess wrong: [flow/README.md](../../flow/README.md) ("Placer directive"). Tests: [flow/tests/test_299_place_directive.py](../../flow/tests/test_299_place_directive.py) (parsing, refusals, the default's absence of any Tcl line, the manifest, the gate record).
- **Default unchanged, proved on the real builds.** Brief 297's six builds were rebuilt with the new code and the key absent. **All six reproduced 297's records exactly**: the placement hash after `place_design` and `phys_opt_design`, the placement hash after routing, the routing hash and the routed WNS of the test clock (table below). Only the build ID differs (it hashes every flow file, and the flow changed).
- Not measured: that a directive repeats (the same directive on the same inputs giving the same placement). The six reproductions show it for the no-directive path only.

## Setup

- Harness: brief 296's, unchanged ([designs/b296_nexys_regpair](../../designs/b296_nexys_regpair/README.md); no new design folder). `igmp_join` N_GROUPS 4, `base` and `reg_in`, built at 296's build clock for this pair, 134.286 MHz (target 7.447 ns), 2 Vivado threads as in 297, the same for all twelve builds. The sweep (91 clocks from 100 to 464 MHz, 5 runs per step, up-sweep stopped two steps after the first all-fail step, then a down-sweep), the failure rule (a run fails if `done` is not seen or a signature, word count or sub-signature differs) and **3 loads per bitstream** are 296's and 297's. No switch is read.
- **Six placements per variant**, each built for both variants with the same setting ([builds.py](builds.py)): r1 to r3 are brief 297's (no directive; `timing_margin_ns` 0, 0.10, 0.20), rebuilt from 297's own generator and counted with 297's board results because they reproduced exactly; n1 to n3 are new: `Explore`, `AltSpreadLogic_high`, `ExtraNetDelay_high` (margin 0). The replacement list (ExtraTimingOpt, AltSpreadLogic_medium, and so on) was not needed: all twelve placements are distinct by brief 284's fingerprint.
- A fingerprint is the cell hash after `place_design` and `phys_opt_design`, and the cell hash and the routing hash after `route_design` (`flow/placement_id.py`), read from each build's `placement_id.json`. Tool Fmax is 1000 / (T - WNS) of the test clock in the post-route timing summary, slow corner, T = 7.447 ns. A build's first failure is the median over its 3 loads of the lowest clock of the up-sweep at which any of 5 runs fails.

## Measured

From [records/summary.json](records/summary.json) (made by `summarise.py` from [records/builds.json](records/builds.json) and [records/board](records/board)); the reproduced builds use brief 297's board result for the same fingerprint.

| Build | Variant | Directive | Margin (ns) | Placement hash after routing (12) | Routing hash (12) | Routed WNS (ns) | Tool Fmax (MHz) | First failure per load (MHz) | Build's first failure (MHz) | First failure / tool Fmax | Board result from |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `b297_pt_igmp_base_p1` | `base` | none | 0 | `c9e1a12f68f8` | `c28ac5e282aa` | -0.162 | 131.4 | 325.0, 325.0, 325.0 | **325.0** | 2.473 | brief 297, reproduced |
| `b297_pt_igmp_reg_p1` | `reg_in` | none | 0 | `f1076a79d50c` | `e77e72a94e1f` | -0.247 | 130.0 | 330.0, 330.0, 330.0 | **330.0** | 2.539 | brief 297, reproduced |
| `b297_pt_igmp_base_p2` | `base` | none | 0.1 | `f873555bde93` | `a90fe71734ef` | -0.423 | 127.1 | 341.667, 341.667, 341.667 | **341.667** | 2.689 | brief 297, reproduced |
| `b297_pt_igmp_reg_p2` | `reg_in` | none | 0.1 | `4b1b69994abd` | `c028573ac307` | +0.039 | 135.0 | 341.667, 341.667, 341.667 | **341.667** | 2.531 | brief 297, reproduced |
| `b297_pt_igmp_base_p3` | `base` | none | 0.2 | `70d2251b317d` | `7545db65a39f` | -0.471 | 126.3 | 335.714, 335.714, 335.714 | **335.714** | 2.658 | brief 297, reproduced |
| `b297_pt_igmp_reg_p3` | `reg_in` | none | 0.2 | `90adfc0fdb00` | `21f2c366bb62` | +0.025 | 134.7 | 350.0, 350.0, 355.556 | **350.0** | 2.598 | brief 297, reproduced |
| `b299_pt_igmp_base_n1` | `base` | Explore | 0 | `1b2b8f330f29` | `256a8e4e2dce` | -0.234 | 130.2 | 341.667, 341.667, 341.667 | **341.667** | 2.624 | this brief |
| `b299_pt_igmp_reg_n1` | `reg_in` | Explore | 0 | `f071e3690d39` | `3dea41704ef4` | -0.116 | 132.2 | 341.667, 341.667, 341.667 | **341.667** | 2.584 | this brief |
| `b299_pt_igmp_base_n2` | `base` | AltSpreadLogic_high | 0 | `7e98eb08ab04` | `86fdce0ab9cb` | -0.191 | 130.9 | 355.556, 355.556, 355.556 | **355.556** | 2.716 | this brief |
| `b299_pt_igmp_reg_n2` | `reg_in` | AltSpreadLogic_high | 0 | `e51e86501442` | `272b0b485cc4` | -0.165 | 131.4 | 325.0, 325.0, 325.0 | **325.0** | 2.474 | this brief |
| `b299_pt_igmp_base_n3` | `base` | ExtraNetDelay_high | 0 | `008efe71faa1` | `29c299e588d9` | -0.222 | 130.4 | 350.0, 350.0, 350.0 | **350.0** | 2.684 | this brief |
| `b299_pt_igmp_reg_n3` | `reg_in` | ExtraNetDelay_high | 0 | `f5cb89cf9dd7` | `f4b4c50de059` | -0.300 | 129.1 | 325.0, 325.0, 325.0 | **325.0** | 2.518 | this brief |

Ranges and the decision (the rule of [PREREG.md](PREREG.md): "seen beyond placement" if the lowest `reg_in` build first failure is above the highest `base` build first failure, otherwise "not separable"):

| Measure | `base` (6 builds) | `reg_in` (6 builds) | Reading |
|---|---|---|---|
| Board first failure, builds' medians (MHz) | 325.0 to 355.556 (spread 9.4 %) | 325.0 to 350.0 (spread 7.7 %) | lowest registered 325.0 is not above highest base 355.556: **not separable** |
| Median of the six builds' first failures (MHz) | 341.667 | 335.833 | ratio 0.983 (difference -5.834 MHz) |
| Mann-Whitney U of `reg_in` against `base`, exact, two-sided, midranks | | | U = 12.5 of 36, p = 0.426: **not below 0.05** |
| Board all-fail, builds' medians (MHz) | 330.0 to 362.5 | 325.0 to 355.556 | overlap |
| Tool Fmax (MHz) | 126.3 to 131.4 (4.0 %), median 130.3 | 129.1 to 135.0 (4.6 %), median 131.8 | overlap; median ratio 1.012; U = 27.5, p = 0.143 |

Matched pairs (same setting; classes of brief 296: gain at 1.03 or more, loss at 0.97 or less):

| Pair | Setting | Tool ratio (`reg_in` / `base`) | Board ratio, first failure | Class on the board |
|---|---|---|---|---|
| r1 | none, margin 0 | 0.989 | 1.015 | none |
| r2 | none, margin 0.10 | 1.062 | 1.000 | none |
| r3 | none, margin 0.20 | 1.067 | 1.043 | gain |
| n1 | Explore | 1.015 | 1.000 | none |
| n2 | AltSpreadLogic_high | 1.004 | 0.914 | loss |
| n3 | ExtraNetDelay_high | 0.990 | 0.929 | loss |
| (296's one pair, context) | | 1.041 | 1.043 | gain |

## Readings

- **No gain is seen beyond placement, and none is seen at all in the medians.** Six placements per variant move the board first failure by 9.4 % (base) and 7.7 % (registered), more than the 5.1 and 6.1 % that three placements of the margin family gave in brief 297, so the noise a decision has to beat is larger than 297 showed. Both of 296's figures (335.714 and 350.0 MHz) lie inside both ranges. The rank test gives p = 0.43 for six against six, and the medians go the other way (0.983). A test that could see a 2 to 4 % difference would have needed the ranges to be narrower than they are; this one cannot, and does not show that no gain exists.
- **The directive-drawn placements widened the range, not the margin family alone.** The three new `base` builds failed at 341.667, 355.556 and 350.0 MHz (the two highest of the six base values are among them), the three new `reg_in` builds at 341.667, 325.0 and 325.0 MHz. Two placements of the registered variant (AltSpreadLogic_high and ExtraNetDelay_high) failed at 325.0 MHz, the lowest value of any build, although their tool Fmax (131.4 and 129.1 MHz) is inside the range of the others. A directive is a different search strategy, so the new values are not independent draws.
- **The tool's Fmax does not rank the placements on the board.** Across the twelve builds the highest tool Fmax (135.0 MHz, `reg_in` r2) failed at 341.667 MHz, equal to the base r2 build whose tool Fmax was 127.1 MHz; the lowest base tool Fmax (126.3, r3) failed higher (335.714) than the highest base tool Fmax (131.4, r1; 325.0). The first failure was 2.47 to 2.72 times the tool Fmax of its build (expected 2.2 to 2.8 in 297's pre-registration; not pre-registered here).
- **The worst paths are the same kind in every build.** In all six `base` builds the worst setup path is the generator's frame ROM into a checksum accumulator (`fsel_reg` to `ip_acc` or `ig_acc`, 15 to 17 levels); in all six `reg_in` builds it is inside the block (`lfsr` or `q_mrt_r` into the random-delay multiplier register `rq`, 9 to 11 levels). The registered variant removes the first path, which is why its tool Fmax is higher in four of six pairs (r2, r3, n1, n2), but the board shows the same failure groups (0 and 1: the transmit stream and events) in all 36 loads and did not follow it.
- **Failures are sharp.** In 30 of 36 loads the first failing step is also the all-fail step; in the other six (loads 2 and 3 of `b297_pt_igmp_base_p1`, loads 1 and 2 of `b297_pt_igmp_reg_p3` and of `b299_pt_igmp_base_n2`) the all-fail step is one grid step higher; no load had a failing step more than one step above its first.
- **Expectations written first** (PREREG), scored: a spread within a variant of 5 to 8 % (measured 9.4 % and 7.7 %: the base was above it); the medians differing by 1 to 3 % in favour of `reg_in` (measured 1.7 % in favour of `base`: missed); the ranges overlapping and p above 0.05 (as expected).
- **Conditions.** XADC die temperature 30.95 to 32.72 C at every step of every load and VCCINT 1.0049 to 1.0072 V (the readings are in the records; no step came near the 85 C stop). The XADC cannot see fast supply droop; brief 295 found the failure clock sensitive to the core supply, so a droop between readings is not excluded.

## Records

- [PREREG.md](PREREG.md): the pre-registration (no amendment).
- [builds.py](builds.py) (the placements, the directives, the replacement list; the reproductions come from brief 297's own generator), [build_all.sh](build_all.sh) (builds in one heavy slot), [board_hold.sh](board_hold.sh) (one board hold, three loads, under the board lock), [collect.py](collect.py) and [summarise.py](summarise.py) make [records/builds.json](records/builds.json), [records/summary.json](records/summary.json) and [records/summary.md](records/summary.md).
- [records/board](records/board): the board results (copies of `results/board_v2/<build>.json` for the six new builds, and brief 297's for the six reproduced ones: every step of every load, each run's signature, word count, sub-signatures and the XADC readings). [records/builds](records/builds): each build's timing summary, worst path, power, utilisation, gates, manifest and `placement_id.json` (the fingerprint).
- Bitstreams are not committed; their SHA-256 and build IDs are in `records/builds.json`. Each build's Vivado peak (anonymous memory of the scope) was 2.3 GiB (declared 4G); builds took 4.6 to 12.7 minutes (the `ExtraNetDelay_high` builds 11 and 12.7 minutes, `AltSpreadLogic_high` 6 and 8.4).
- The board was left with the `igmp_reg_n3` bitstream loaded in SRAM (the last load of the last hold); nothing was written to flash.

## Known gaps and limits

- Six placements per variant; one block pair, one die, one board, one temperature (31 to 33 C); one routing per bitstream and a grid 1.5 % wide (a first-failure figure is a grid step). The result is about these twelve numbers.
- The placements are drawn by a margin (three, from 297) and by three placer directives, chosen before any build; they are not independent random draws, and a different choice of directives could give a different range. With no seed in Vivado 2026.1 the flow still has no way to draw many independent placements; a larger set would need more directives, combinations of them with margins, or a per-run perturbation that does not exist yet.
- Both variants get the same setting, so the pairs are matched in setting, not in placement.
- "Not separable" does not show there is no gain: the test cannot see one of 2 to 4 % when the placements spread by 8 to 9 %.
- The reproduced builds count with brief 297's board results: the bitstreams differ from 297's only in the build ID (USR_ACCESS), the placement and routing hashes are equal, and no new board run was made for them. A reproduction of a directive build (the same directive twice) was not run.
- The stimulus does not exercise every path every clock (brief 296's limits apply). The boundary stand-in is logic in the same die. XADC readings are at step start and end only. A signature names the group of outputs that went wrong, not the bit or the path.
- The setting is measured on `xc7a100tcsg324-1` only; another family may accept other directives.

## Reproduce

Each step needs the one before it; the board steps need the board lock and run for about 10 minutes each. The bench for `designs/b296_nexys_regpair` and the reference signatures are brief 296's.

```
python3 results/299_regpair_more_placements/builds.py gen          # writes designs/b299_pt_<id>/ (new builds) and designs/b297_pt_<id>/ (reproductions); git-ignored
results/299_regpair_more_placements/build_all.sh igmp_base_r1 igmp_reg_r1 igmp_base_n1 igmp_reg_n1 igmp_base_n2 igmp_reg_n2 igmp_base_n3 igmp_reg_n3 igmp_base_r2 igmp_reg_r2 igmp_base_r3 igmp_reg_r3   # heavy slot, about 2 hours
results/299_regpair_more_placements/board_hold.sh igmp_base_n1 3    # board lock, JTAG SRAM only; likewise for the other five new builds
python3 results/299_regpair_more_placements/collect.py && python3 results/299_regpair_more_placements/summarise.py
```
