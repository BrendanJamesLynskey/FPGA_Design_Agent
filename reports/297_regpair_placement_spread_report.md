# Brief 297 report: is igmp_join's 4 % registered-boundary gain real, or one placement's luck?

Plain headline: **not separable. Three different placements of each variant of `igmp_join` (N_GROUPS 4) on the Nexys A7-100T first failed, for the base, at 325.0, 335.714 and 341.667 MHz and, for the registered variant (`reg_in`), at 330.0, 341.667 and 350.0 MHz; the ranges overlap, so the 4.3 % gain of brief 296 (350.0 against 335.714 MHz) is inside the 5 to 6 % that one variant's placements spread by. The three matched pairs gave board ratios of 1.015, 1.000 and 1.043; the medians of the three builds differ by 1.018.** The tool's Fmax ranges overlap too (base 126.3 to 131.4 MHz, registered 130.0 to 135.0 MHz). One die at 31 C, one routing per bitstream, JTAG SRAM only.

## Done

- Pre-registration first ([PREREG.md](../results/297_regpair_placement_spread/PREREG.md), committed and pushed before any build, no amendment): `igmp_join` N_GROUPS 4, base and `reg_in`, in brief 296's harness at its build clock for this pair (134.286 MHz); three placements per variant made different by the flow's own `timing_margin_ns` (0, 0.10, 0.20 ns, with a replacement list for a duplicate fingerprint); the measures; the decision rule ("seen beyond placement" if the lowest registered first failure is above the highest base first failure, "not separable" if the ranges overlap).
- Six builds in one heavy slot (Vivado 2026.1, memory cap 4G, measured peak 2.3 GiB, about 4.5 minutes each). All six placements are distinct by brief 284's fingerprint (cell hash after place and `phys_opt`, and routing hash), so no replacement was needed.
- Six board holds of about 10 minutes (3 loads each, 5 runs per step, brief 296's grid and rule), each under `_handoff/nexys_board.lock`, released between holds. No switch was read.
- Records, README, this report, the design reuse (no new design folder), the README row, the journal line, a clause in `docs/ip_variants.md`, the site entry.

## How it was verified

- Builds: `results/297_regpair_placement_spread/build_all.sh`; `collect.py` reads the routed WNS of the test clock from each post-route timing summary and the fingerprint from `placement_id.json`.
- Board: `board_hold.sh <build> 3`; the program step checks the device, the build ID and the power and junction gates. Die temperature 30.95 to 32.31 C and VCCINT 1.0049 to 1.0071 V at every step.
- The harness and its tests are brief 296's (unchanged). Before each push: `flow/tests/test_105a_constraint_gates.py`, `flow/tests/test_144_verified.py` and `flow/lint.sh` with the generated build folders out of `designs/`; `python flow/doccheck.py --check --strict`, `pytest site/tests` and the site build for the last commit (in the PR description).

## What the numbers say (and do not)

- The decision, by the rule written first: lowest registered first failure 330.0 MHz is not above the highest base first failure 341.667 MHz, so **not separable**; the same rule on the tool's Fmax (130.0 against 131.4 MHz) also gives not separable.
- Brief 296's two figures (335.714 and 350.0 MHz) are both inside the ranges found here, and pair p3 reproduces its ratio (1.043); the other two pairs show 1.015 and 1.000. The 4.3 % is therefore a value a placement can give; it is not shown to be a property of the variant.
- A variant's placements spread by 5.1 % (base) and 6.1 % (registered) in board first failure. The tool's Fmax does not rank the placements (the base build with the lowest tool Fmax failed higher than the one with the highest).
- In the three base builds the worst path is the harness-to-block checksum path that `reg_in` removes; in the three registered builds it is inside the block. The tool's ratio is 1.062 and 1.067 where the registered variant closes at 134.286 MHz and 0.989 where it does not, so even the tool's ratio depends on the placement.
- First failure over tool Fmax: 2.47 to 2.69 in the six builds (expected 2.2 to 2.8).

## What is illustrative

- The margin as the lever (the flow has no placer seed or directive): the three placements are a family made by asking the tool for 0, 0.10 and 0.20 ns more margin, not independent draws; the sizes of the spreads (5.1 and 6.1 %) belong to this family and to a 1.5 % grid.
- The pair p1 to p3 labels, which stand for the margins.

## Known gaps

- See [the results README](../results/297_regpair_placement_spread/README.md#known-gaps-and-limits): three placements per variant, one block pair, one die, one temperature; the lever; the stimulus does not exercise every worst path every clock; a "not separable" result does not show that there is no gain.

## Gotchas

- The build flow refuses a Vivado run while the board's JTAG Vivado session counts toward its one-job limit: all six builds ran first, between holds, and the board holds ran afterwards.
- The six generated build directories (`designs/b297_pt_*`) must be out of `designs/` when `test_144_verified.py`, `flow/lint.sh` and doccheck run; they were moved aside after the last board hold.
- `timing_margin_ns` only takes values 0 to 0.5 and applies to the design clocks; the reported WNS in `timing_summary.rpt` is without it (taken off before routing), which is what the tool Fmax uses.

## Follow-ups for the planner

- If a decision depends on a 2 to 4 % difference between variants of one block, it needs more placements than three or a lever with more spread (a placer seed does not exist in the flow; a per-run perturbation such as `phys_opt` or placer directives would have to be added to `flow/build.tcl`).
- The brief-296 sentence in `docs/ip_variants.md` now carries a clause pointing here.

## Course impact

- None.

## How to explain this in an interview

- The first test saw a 4 % gain from registering a block's inputs on a real chip, but that was one placement of each build; rebuilding each three ways showed the same variant moving by 5 to 6 % from placement alone, so the gain could not be told apart from luck, and the right claim is that it was not separable at three placements. A test that can only see differences larger than its own noise should say so before it is run, and the decision rule was written first for that reason.
