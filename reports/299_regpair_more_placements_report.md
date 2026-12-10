# Brief 299 report: a placer setting in the flow, then six placements per variant of igmp_join

Plain headline: **the registered variant's gain is not separable from placement, and with six placements per variant the medians go the other way. On the Nexys A7-100T the base of `igmp_join` (N_GROUPS 4) first failed between 325.0 and 355.556 MHz and the registered variant (`reg_in`) between 325.0 and 350.0 MHz; the medians are 341.667 and 335.833 MHz (a ratio of 0.983), and the rank test (Mann-Whitney U = 12.5 of 36, exact two-sided p = 0.426) is not below 0.05. The six matched pairs run from 0.914 to 1.043, so brief 296's 4.3 % is one value a placement can give.** The flow now has a documented placer setting, `place_directive`; Vivado 2026.1 has no placer seed. One die at 31 to 33 C, one routing per bitstream, JTAG SRAM only.

## Done

- **Part A, the setting.** `build.yaml` key `place_directive` (`flow/prepare.py`, `flow/build.tcl`; recorded in `prepare.json`, `place_directive.txt`, `gates.json` and the build manifest). Checked on the installed Vivado 2026.1: `place_design` has `-directive`, `-subdirective`, `-no_psip`, `-net_delay_weight`, `-no_timing_driven`, and **no seed** (no option; nothing in `list_param`), so no seed was added. `AggressiveExplore` is listed in the tool's help but refused for this part; thirteen other names were accepted and are the allowed list. Tests: `flow/tests/test_299_place_directive.py` (25 cases). Documentation: `flow/README.md` ("Placer directive": eight things a user could guess wrong) and the clause in `docs/ip_variants.md`. No KB or skill text was changed: no entry states the flow has a placer setting (the older "Vivado's placer has no seed" lines in `designs/b100_rapidwright` and `designs/b102_managed_pr` stay true).
- **Default unchanged, shown on real builds.** Brief 297's six builds were rebuilt with the new code and no key: placement hash after place, placement hash after routing, routing hash and routed WNS all equal 297's records, six of six.
- **Pre-registration first** ([PREREG.md](../results/299_regpair_more_placements/PREREG.md), committed and pushed before any measuring build; no amendment): six placements per variant (r1 to r3 = 297's, n1 to n3 = `Explore`, `AltSpreadLogic_high`, `ExtraNetDelay_high`), a replacement list for duplicates, 297's builds counted only if reproduced, the decision rule ("seen beyond placement" if the lowest registered first failure is above the highest base first failure), and the exact Mann-Whitney test as a second reading.
- **Twelve builds** in one heavy slot (Vivado 2026.1, memory cap 4G, measured peak 2.3 GiB each, 4.6 to 12.7 minutes). All twelve placements are distinct by brief 284's fingerprint; no replacement was needed.
- **Six board holds** (the new builds; about 10 minutes each, 3 loads, brief 296's grid and rule), each under `_handoff/nexys_board.lock`, released between holds. The reproduced builds count with brief 297's board result for the same fingerprint.
- Records, README, this report, the README row, the journal line, the `docs/ip_variants.md` clause, the site entry.

## How it was verified

- Part A: `flow/tests/test_299_place_directive.py`, `flow/tests/test_prepare.py`, `flow/tests/test_54_reproducible.py`, `flow/tests/test_33_build_cache.py` (the manifest's directive record and the cache key); the directive was seen reaching Vivado in the build logs and in `place_directive.txt` of each new build; the build manifests list `place_design: <directive>`.
- Builds: `results/299_regpair_more_placements/build_all.sh`; `collect.py` reads the routed WNS from each post-route timing summary and the fingerprint from `placement_id.json`; `summarise.py` compares the six reproductions with brief 297's records and applies the pre-registered rule.
- Board: `board_hold.sh <build> 3`; the program step checks the device, the build ID and the power and junction gates. Die temperature 30.95 to 32.72 C and VCCINT 1.0049 to 1.0072 V at every step.
- The statistic is computed by `summarise.py` (all 924 assignments of the pooled midranks); two sanity cases were run (complete separation gives p = 0.0022, identical samples p = 1.0).
- Before each push: `flow/tests/test_105a_constraint_gates.py`, `flow/tests/test_144_verified.py`, `flow/lint.sh` with the generated build folders out of `designs/`; `python flow/doccheck.py --check --strict`, `pytest site/tests` and the site build for the last commit (see the PR).

## What the numbers say (and do not)

- By the rule written first: lowest registered first failure 325.0 MHz is not above the highest base first failure 355.556 MHz: **not separable**. The tool's Fmax gives the same (129.1 to 135.0 MHz against 126.3 to 131.4 MHz; p = 0.143).
- A variant's placements spread by 9.4 % (base) and 7.7 % (registered) over six, more than the 5.1 and 6.1 % of three placements in brief 297: the noise a decision must beat is larger than 297 showed. A 2 to 4 % gain cannot be seen against it with twelve builds.
- Three of six pairs show the registered variant at 1.000 to 1.043 times the base, three at 0.914 to 1.000; the two lowest registered builds (325.0 MHz) are both directive placements.
- The tool's Fmax does not rank the placements on the board. The worst setup path is the generator-to-checksum path in all six base builds and a path inside the block in all six registered builds, as in 297.
- Pre-registered expectations: spread 5 to 8 % (the base's 9.4 % was above it), medians 1 to 3 % in favour of `reg_in` (the other way: missed), overlap and p above 0.05 (as expected).

## What is illustrative

- The directive-drawn placements: a directive is a different search strategy, not a seed, so n1 to n3 are a deliberate family, not independent draws; the sizes of the spreads belong to these twelve placements and a 1.5 % grid.
- The pair labels r1 to r3 and n1 to n3, which stand for the settings.

## Known gaps

- See [the results README](../results/299_regpair_more_placements/README.md#known-gaps-and-limits): six placements per variant, one block pair, one die, one temperature; the levers; the reproduced builds count with brief 297's board results; a repeat of a directive was not run; "not separable" does not show there is no gain; the setting is measured on one part.

## Gotchas

- The build flow refuses a Vivado run while the board's JTAG Vivado session counts toward its one-job limit: all twelve builds ran first, between holds, and the board holds ran afterwards.
- The generated build directories (`designs/b297_pt_*`, `designs/b299_pt_*`) must be out of `designs/` when `test_144_verified.py`, `flow/lint.sh` and doccheck run.
- Changing any flow file changes the build ID of every build (it hashes the flow's Tcl and Python), so a rebuild does not give 297's bitstream bit for bit; the placement and routing hashes are what show it is the same build. The reproductions had to be built from 297's own generator, in its folder names: the build stamp is a hash of the sources and the constraints file, whose first comment line names the folder.
- Directive build times differ: `ExtraNetDelay_high` took 11 and 12.7 minutes against 4.6 to 5.3 for no directive; `AltSpreadLogic_high` 6 and 8.4. Plan a slot with that in mind.
- `AggressiveExplore` appears in `help place_design` but is refused for the Artix-7 part.

## Follow-ups for the planner

- A decision that depends on a difference of a few percent between variants needs either many more placements or a quieter measure than the first failure of a stimulus on one die; with no seed, drawing many independent placements needs the directive and margin combinations, or a per-run perturbation that does not yet exist. A better use of the board may be a larger count of placements of one build pair at a clock inside the spread, counting failures, rather than a first-failure sweep per bitstream.
- If a directive repeat is wanted as evidence that a directive is deterministic, one build of one directive twice would show it (about 5 minutes).
- Agent sessions refuse `place_directive` (`BUILD_YAML_KEYS` unchanged). If the closure search should be able to set it through `build.yaml`, that is a decision for the planner; `flow/closure_recipe_run.py` and `flow/tournament.py` have their own directive handling.

## Course impact

- None.

## How to explain this in an interview

- Brief 297 could not tell a 4 % gain from placement noise because the flow had no placer setting, so I added a documented one (and checked the tool has no seed), rebuilt the earlier builds to prove the default was unchanged, and measured six placements per variant: the placements alone spread the failure clock by 8 to 9 %, the registered variant's median was slightly lower, and a rank test said p = 0.43. The lesson is to measure the noise before reading a small effect, and to write the decision rule first.
