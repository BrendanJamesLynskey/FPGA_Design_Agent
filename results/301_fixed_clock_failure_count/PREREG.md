# Pre-registration, brief 301: can a fixed-clock failure count see a 2 to 4 % design effect that first-failure sweeps cannot?

Written 2026-12-08 11:01:42 (stamped with `date`), before any measuring build and before any board run of this brief. Part `xc7a100tcsg324-1` (Nexys A7-100T), Vivado 2026.1, JTAG SRAM loads only, never flash.

## Question

Brief 299 found the first-failure clock of `igmp_join` (N_GROUPS 4) moves 7.7 to 9.4 % with placement alone, on a 1.5 % grid, so a 2 to 4 % effect of `reg_in` against `base` was not separable (p 0.43). Would holding the clock fixed at a few points and counting failures, per group and per load, on more placements, separate it?

## Design (what would be run if the power note allows it)

- Pair: `igmp_join` N_GROUPS 4, `base` and `reg_in`, brief 296's harness unchanged, build clock 134.286 MHz, 2 Vivado threads as in 297 and 299.
- Placements: 299's twelve (reproduced from 297's and 299's own generators and folder names; fingerprints checked against brief 284's records in 299; a build that does not reproduce is replaced from the list n4 ExtraTimingOpt, n5 AltSpreadLogic_medium, n6 ExtraPostPlacementOpt, n7 ExtraNetDelay_medium), plus up to four more per variant from the same list. At most 20 builds in all.
- Fixed test clocks: 330, 340 and 350 MHz (inside the 325 to 356 MHz spread of 299; MMCM settings chosen from the grid as 296 to 299), 5 runs per point, 3 loads per bitstream, 2^20 clocks per run, 296's failure rule.
- Measure per placement: the number of failing runs summed over the three points and the three loads (0 to 45), and the failing-group set; summary per variant; test: exact (or permutation) Mann-Whitney of `reg_in` against `base`, two-sided, alpha 0.05.

## Power note, from 299's data only (no build, no board): [power.py](power.py), [records/power.md](records/power.md)

- The noise is the placement-to-placement spread of the first-failure clock: pooled standard deviation of log(first failure) over 299's twelve builds. A different measure of the same build cannot lower it, only read the build's own threshold more finely.
- Three measures were simulated (600 repetitions of a 400-permutation test each): the 1.5 % sweep; "continuous", the best any fixed-clock count could do (the threshold read exactly); and the three fixed clocks above scored 0 to 3. Two noise models: normal with the pooled sd, and a bootstrap of 299's twelve values.
- **Rule, written before the run of power.py:** the design "can detect" a 2 to 4 % effect if power at a true 4 % difference is at least 0.80 with the largest allowed n (10 per variant) for the measure, under both noise models. **If it cannot, the board step is not run and the brief reports the power note.**

## Expected (a guess, not a rule)

Power at 4 % near 0.7 even for an exact reading, and about 0.2 at 2 %; so the board step is not run.

## Amendments

Any choice made after seeing a result is added here, dated, with the word "amendment".

- 2026-12-08 amendment (stated for honesty, no effect on the outcome): `power.py` with the rule in its header was written and run before this file was committed, so this file was not pushed before the power run. No build and no board run had been made. The numbers in `records/power.md` are that run's.
