# Pre-registration, brief 297: is igmp_join's 4 % registered-boundary gain real, or one placement's luck?

Written 2026-12-08 02:36 (stamped with `date`), before any build and before any board run of this brief. Part `xc7a100tcsg324-1` (Nexys A7-100T), Vivado 2026.1, JTAG SRAM loads only, never flash.

## Question

Brief 296 found `igmp_join` (N_GROUPS 4) `reg_in` first failing at 350.0 MHz on the board against the base's 335.714 MHz (ratio 1.043), matching the tool's ratio of the two builds
(1.041). One routing per variant, so the 4 % cannot be split from placement. Is the registered variant's gain seen beyond placement, when each variant is built with three genuinely
different placements?

## Design

- Block and harness: `igmp_join` N_GROUPS 4, variants `base` and `reg_in`, in 296's harness (`designs/b296_nexys_regpair`, used unchanged: no new design folder) at 296's build clock for pair B,
  **134.286 MHz** (MMCM M 47, D 5, O 7, a 7.447 ns target), the same for both variants and for every build. Stimulus, 2^20 clocks per run, signatures and reference signatures
  (`results/296_nexys_registered_margin/reference.json`) are 296's; the sweep, grid (91 clocks, 100 to 464 MHz), failure rule and 3 fresh loads per bitstream are 296's
  (`flow/board_check.py`, 5 runs per step, up-sweep stopped two steps after the first all-fail step, then a down-sweep).
- **Three placements per variant, 6 bitstreams** (`builds.py`). Brief 296's builds are not reused: they recorded no placement fingerprint (brief 284's fingerprint was in the flow, but the
  build directories were not kept and the records hold no fingerprint), so their settings and fingerprint cannot be shown reproduced. All 6 are new builds. 296's board figures
  (335.714 and 350.0 MHz) are quoted as context only and are not in the decision.
- **The pre-chosen means of making placements differ:** the flow's own `timing_margin_ns` (`build.yaml`; brief 20 part B, UG949 ch. 6 "Overconstraining the Design": an implementation-only
  setup margin on every design clock, taken off before routing, so the reported WNS and the tool Fmax are without it). The flow has no placer-directive or seed setting, and a
  different build clock would break the "296's build clock" requirement; the margin changes what the placer and `phys_opt_design` optimise towards and so gives a different placement,
  the same lever brief 178d used by changing the period. Both variants always get the same setting.

  | Placement | `timing_margin_ns` |
  |---|---|
  | p1 | 0 (the flow's default; no margin) |
  | p2 | 0.10 |
  | p3 | 0.20 |

  Replacement list, used in this order if a build's fingerprint equals that of another build of the **same variant** (a duplicate is the later build; the duplicate's setting is
  dropped and the next setting is built for both variants so the pair stays matched): 0.05, 0.15, 0.30, 0.40, 0.50 (the flow's limit). If the list runs out, the number of
  distinct placements reached is the number reported and the rule below applies to those. A duplicate is judged by the cell hash of `flow/placement_id.py` (brief 284: `placement_sha256`
  after place and `phys_opt`; the routing hash is also recorded; the same placement with a different routing is a second routing, not a second placement, and is replaced as a duplicate).
  The fingerprint is read from the build's `placement_id.json`.
- Each placement setting is built for both variants, so a pair per placement (same margin) is also compared.

## Measures (from committed records)

1. Per build: the settings (margin, clock), the placement fingerprint (placement and routing hash), the tool Fmax `1000 / (T - WNS)` (test clock, post-route, slow corner, T = 7.447 ns),
   the board first failure per load (the lowest clock of the up-sweep at which any of 5 runs fails), and its median over the 3 loads.
2. Per variant: the range (lowest to highest) of the per-build board first failure (build medians), and of the tool Fmax.
3. The difference between variants: the lowest `reg_in` first failure over the highest `base` first failure, and the ratio of the medians of the builds' medians.

## Decision rule (stated now)

- **"Seen beyond placement"** if the lowest registered first-failure (the lowest of the three `reg_in` builds' medians) is **above** the highest base first-failure (the highest of the three
  `base` builds' medians): the two ranges do not overlap.
- **"Not separable"** if the ranges overlap (the lowest registered is at or below the highest base). Equal values count as overlap.
- "Not decided" for a variant whose build did not fail by 464 MHz or whose sweep was not valid; the decision then uses the builds that did and says so.
- The tool's Fmax ranges are reported on the same terms (same rule on the tool figures) as a second reading, not as a replacement.
- Ties and unanticipated cases are not resolved after seeing the result except by a dated amendment below.

## Expected (written before any build; a guess, not a rule)

Each of the 6 builds' first failure 2.2 to 2.8 times its tool Fmax (296: 2.58 for both igmp builds, 2.23 to 2.33 for arp); a placement-to-placement spread within a variant of 3 to 6 %
(brief 293: a single run is good to 5 or 6 %), so the two ranges are more likely to overlap than not; the registered tool Fmax is expected at or above the base's in most pairs
(the base's worst path is the generator-to-checksum path, which the registered variant removes) but the margin is expected to move which path is worst in some builds.

## Board and conditions

`_handoff/nexys_board.lock` with noclobber, each hold under 30 minutes (one bitstream, 3 loads, about 11 minutes), released between sweeps; brief 295 shares the board. No switch is read
(SW0 is never read). A step whose XADC die temperature passes 85 C is stopped. Vivado builds only in a heavy slot (`take_heavy_slot.sh`), between board holds (the build flow refuses a Vivado
run while the board's JTAG Vivado counts, as found in 296). The board is left with the last bitstream in SRAM; nothing is written to flash.

## Not claimed

Anything about other blocks, dice, temperatures or voltages; that a margin-driven placement is a representative placement (it is one lever of a different kind from a seed); that three
placements give the full spread of a variant; a safe clock. A first failure is this stimulus's first wrong answer on this die.

## Amendments

Any choice made after seeing a result is added here, dated, with the word "amendment".
