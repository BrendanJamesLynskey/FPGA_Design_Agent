# Pre-registration, brief 299: a placement setting in the flow, then enough placements to resolve igmp_join's registered-boundary gain

Written 2026-12-08 (stamped with `date` below), before any measuring build and before any board run of this brief. Part `xc7a100tcsg324-1` (Nexys A7-100T), Vivado 2026.1, JTAG SRAM loads only, never flash.

Stamp: 2026-12-08 07:31:40 (from `date`).

## Question

Brief 297 built three placements of each variant of `igmp_join` (N_GROUPS 4) and found the board first-failure ranges overlapping (base 325.0 to 341.667 MHz, `reg_in` 330.0 to 350.0 MHz), so a 2 to 4 % gain is "not
separable". Its placements came from `timing_margin_ns` because the flow had no placer setting. With six placements per variant, drawn by a documented placer setting, is the registered variant's gain seen beyond placement?

## Part A: the flow setting (code, already written when this file was committed; the measuring builds below use it)

- **What exists in Vivado 2026.1** (measured on the installed tool, `help place_design` and trials on the `xc7a100tcsg324-1` part): `place_design -directive <name>`, `-subdirective`, `-no_psip`, `-net_delay_weight`, `-no_timing_driven`. **There is no
  placer seed**: no `place_design` option and no entry in `list_param` names one. None is added or invented. `AggressiveExplore` is listed in the tool's help but is refused for this part ("not a recognized directive"). Directives accepted on this part: Default, Explore, RuntimeOptimized,
  Quick, ExtraNetDelay_high, _medium and _low, ExtraPostPlacementOpt, ExtraTimingOpt, EarlyBlockPlacement, AltSpreadLogic_high, _medium and _low, WLDrivenBlockPlacement (the SSI_* names are accepted but act only on stacked-silicon parts).
- **The setting:** `build.yaml` key `place_directive` (`flow/prepare.py`; a name from the list above, refused otherwise), passed by `flow/build.tcl` as `place_design -directive <name>`. Absent: the flow's plain `place_design`, as before. The setting is written into
  `inputs.tcl` only when set, so it is part of the build's identity (build cache key, build ID, manifest `settings.directives.place_design`), and into `place_directive.txt` of the build and the gate record.
- **Default unchanged:** a build without the key must give the same placement fingerprint (brief 284: placement hash after `place_design` and `phys_opt_design`, routing hash after `route_design`) as today. The proof is the reproduction builds below: brief 297's six builds, made
  with the unchanged key-less flow code path, must give 297's recorded hashes.

## Design

- Block and harness: `igmp_join` N_GROUPS 4, variants `base` and `reg_in`, in brief 296's harness (`designs/b296_nexys_regpair`, unchanged; no new design folder) at 296's build clock for pair B, **134.286 MHz** (MMCM M 47, D 5, O 7, 7.447 ns target), the same
  for both variants and for every build, built with 2 Vivado threads as in 297. Stimulus, 2^20 clocks per run, signatures, reference signatures, the sweep (91 clocks, 100 to 464 MHz, 5 runs per step, up-sweep stopped two steps after the first all-fail step, then a down-sweep),
  the failure rule and **3 loads per bitstream** are 296's and 297's (`flow/board_check.py`).
- **Six placements per variant, twelve in all** (`builds.py`), each placement built for both variants with the same setting:

  | Placement | `place_directive` | `timing_margin_ns` | Source |
  |---|---|---|---|
  | r1 | none | 0 | brief 297's p1, rebuilt |
  | r2 | none | 0.10 | brief 297's p2, rebuilt |
  | r3 | none | 0.20 | brief 297's p3, rebuilt |
  | n1 | Explore | 0 | new |
  | n2 | AltSpreadLogic_high | 0 | new |
  | n3 | ExtraNetDelay_high | 0 | new |

- **Brief 297's builds count only if reproduced exactly.** r1 to r3 are rebuilt with 297's own generator (`results/297_regpair_placement_spread/builds.py`, unchanged, into its own folder names, so the sources and their hash are 297's) and the new flow code. A reproduced build counts
  as 297's build, with 297's recorded board result for it (the bitstream differs from 297's only in the build ID in USR_ACCESS, which changes when any flow file changes; the placement and routing are the same cells, sites and routes), **if and only if** its placement hash (after place and
  `phys_opt`, and after routing) and its routing hash both equal the values in `results/297_regpair_placement_spread/records/builds.json`. A build that does not reproduce is not 297's: it is swept on the board here (3 loads) and counted as a build of this brief if its fingerprint is distinct
  from the others of the same variant; 297's figure for that setting is then context only.
- **Duplicates.** Distinctness is judged per variant by the placement hash after routing (`placement_sha256` of `placement_id.json`; the same placement with a different routing is a second routing, not a second placement, and is replaced as a duplicate). If a build's fingerprint equals
  that of another counted build of the same variant, the later build in the order r1, r2, r3, n1, n2, n3, n4 and so on is the duplicate; its setting is dropped and the next setting of the replacement list is built for **both** variants so the pair stays matched,
  in this order: n4 ExtraTimingOpt; n5 AltSpreadLogic_medium; n6 ExtraPostPlacementOpt; n7 ExtraNetDelay_medium; n8 WLDrivenBlockPlacement; n9 EarlyBlockPlacement (all with margin 0); n10 Explore with margin 0.10; n11 AltSpreadLogic_high with margin 0.10; n12 ExtraNetDelay_high with margin 0.10.
  If the list runs out, the number of distinct placements reached is the number reported, and the rule below applies to those. A replacement is built only when it is needed.

## Measures (from committed records)

Per build: the settings (directive, margin, clock), the fingerprint (placement hash after place, placement and routing hash after routing), the tool Fmax `1000 / (T - WNS)` (test clock, post-route, slow corner, T = 7.447 ns; the period is column 4 of the Clock Summary line), and the board first failure
per load (the lowest clock of the up-sweep at which any of 5 runs fails) and its median over the 3 loads, as in 297. Per variant: the range of the builds' medians and the median of them. Between variants: the lowest `reg_in` first failure over the highest `base` first failure; the difference and
the ratio of the medians; the matched pairs (same setting).

## Decision rule (stated now)

- **"Seen beyond placement"** if the lowest `reg_in` build first failure (the lowest of the `reg_in` builds' medians) is **above** the highest `base` build first failure: the two ranges do not overlap. Equal values count as overlap.
- **"Not separable"** otherwise.
- **Reported beside it, not instead of it:** the difference of the two medians (of the builds' medians, in MHz and as a ratio), and a Mann-Whitney U test of `reg_in` against `base` on the builds' first failures: U for `reg_in`, the exact two-sided p value from all C(12,6) = 924 assignments
  of the midranks (ties get the mean rank; the p value is the share of assignments whose |U - n1 n2 / 2| is at least the observed one), and a plain statement whether p < 0.05. If fewer than six distinct placements are reached for a variant, the exact test is run on the numbers reached.
  A placement that overlaps in the rule but gives p < 0.05 is reported as such, and the decision stays "not separable"; the test is a second reading.
- The tool's Fmax ranges get the same two readings as a second view.
- Pairing by setting (the ratio of `reg_in` to `base` per placement, in 296's classes: gain at 1.03 or more, loss at 0.97 or less) is reported; it is not the decision.
- "Not decided" for a variant whose builds did not fail by 464 MHz or whose sweep was not valid; the decision then uses the builds that did and says so. Ties and unanticipated cases are not resolved after seeing the result except by a dated amendment below.

## Expected (written before any build; a guess, not a rule)

Six placements per variant spread by 5 to 8 % (297: 5.1 and 6.1 % for three); directive-drawn placements land inside or a little wider than the margin-drawn range; the medians of the two variants differ by 1 to 3 % in favour of `reg_in`; the ranges overlap, so "not separable", and the
rank test gives p above 0.05. A result of "seen beyond placement" is possible if the registered variant's tool gain (the generator-to-checksum path it removes) reaches the board in most placements.

## Board and conditions

`_handoff/nexys_board.lock` with noclobber, each hold under 30 minutes (one bitstream, 3 loads, about 11 minutes), released between sweeps; `_handoff/confer_2026-12-07.md` re-read before each hold. Board runs for the new builds only (and a non-reproduced rebuild); 297's results
stand for a reproduced build. No switch is read (SW0 never). A step whose XADC die temperature passes 85 C is stopped. Vivado builds only in a heavy slot (`take_heavy_slot.sh`), between board holds. The board is left with the last bitstream in SRAM; nothing is written to flash.

## Not claimed

Anything about other blocks, dice, temperatures or voltages; that a directive-drawn placement is a representative or an independent draw (a directive is a different search strategy, not a seed); that six placements give the full spread of a variant; a safe clock. A first failure is this stimulus's
first wrong answer on this die. A p value from six builds per variant is a statement about these twelve numbers, which share one die, one stimulus and one grid 1.5 % wide.

## Amendments

Any choice made after seeing a result is added here, dated, with the word "amendment".
