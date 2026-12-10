# Brief 300 report: placer directives for the agent and the closure search, and a directive build repeated

Plain headline: **one directive build repeated exactly. `Explore` on brief 299's `igmp_join` base build, built twice from scratch (build cache off), gave the same placement after place and after route, the same routing and the same routed WNS of -0.234 ns both times, and the same as brief 299's own record of that build; the two bitstream files differ only in three header bytes (the build time).** The result is for one directive on one design. Agent sessions may now write `place_directive` in `build.yaml`, checked against the flow's own list, and the closure search can try three placer directives when asked to; with none asked for, it offers exactly what it offered before.

## Done

- **Pre-registration first:** [PREREG.md](../results/300_closure_place_directive/PREREG.md), pushed before any measuring build, with the pass rule (placement hash after place, placement hash after route, routing hash and WNS all identical on both builds). No amendment.
- **Agent access:** `place_directive` added to `BUILD_YAML_KEYS`; `load_build_cfg` (the build) and `check_artefact` (the write of `build.yaml`) both check the value with `flow.prepare.place_directive`, so `PLACE_DIRECTIVES` is the one list. `AggressiveExplore`, which the part refuses, is refused in a session.
- **Closure search:** `Features.place_directives` (default empty) offers `Explore`, `AltSpreadLogic_high` and `ExtraNetDelay_high` as `place`-step `impl_directive` candidates, weighted below the path rules, the named sets and the AMD sweep. Reason for these three: brief 299 built them on this part and they gave distinct placements; none was shown to improve timing. The 284/287 duplicate check still drops a candidate whose placement and routing equal an earlier node's. The tournament already accepted directive candidates (`impl_extra`, brief 287) and needed no change. The recipe key for `impl_directive` became `dir:place:<name>`.
- **Repeat (heavy slot, declared 3G, cap 4G):** two builds of `b299_pt_igmp_base_n1` with `Explore`; all four fields equal, and equal to 299's record.
- **vivado_peak:** rows for briefs 296, 299 and 300 added to `vivado_samples.csv`; the script now gives `peak 3G` for those designs (it gave the 4G default). Closes the run-order item (tttttt).
- Results README, this report, README row, `flow/README.md` ("Placer directive" items 3 and 8), `docs/closure_recipes.md` ("Placer-directive candidates"), journal line, site entry.

## How it was verified

- `pytest agent/tests/test_300_place_directive.py`: 18 tests (key in the allowed set; three accepted values; four refused values, `AggressiveExplore` among them; key absent or empty; the session follows a swapped flow list; candidates are in the flow's list and the recipe menu; default has no `dir:` candidate; extra candidates change nothing else; an unlisted name raises; a duplicate placement is dropped).
- Default unchanged: the ordered candidate list (recipe, arguments, weight, reason) from `origin/main` (`20942c6ef`) and from this branch with no directive asked for were compared by running both on 192 combinations of the features that drive the rules (`results/300_closure_place_directive/compare_default.py`, record `records/default_unchanged.json`): identical. The existing suites: `test_216_closure_recipes`, `test_284_placement_fingerprint`, `test_248_pblock`, `test_62a_closure` and `test_62b_closure` (these two need the pinned prompts: `FDA_PROMPTS_DIR` set to the knowledge checkout's `prompts`, `FDA_PROMPTS_UNPINNED=1`), `test_59a_ip_tcl`, `test_94_access`, `test_102_stage2`, `test_102_managed`, `flow/tests/test_299_place_directive.py`, `flow/tests/test_287_tournament_fingerprint.py`: all pass.
- Repeat: `results/300_closure_place_directive/repeat_build.sh` then `summarise.py`; `run.json` of each build says `cache: fresh`, `exit_code: 0`, build ID `1beb380d`; `cmp -l` of the two `.bit` files shows three differing bytes, at offsets 218 to 222 (the header's time stamp).
- Before the push: see the PR for `python flow/doccheck.py --check --strict`, `pytest site/tests`, `flow/tests/test_105a_constraint_gates.py`, `flow/tests/test_144_verified.py` and `flow/lint.sh` (generated build folders moved out of `designs/`), and CI.

## What is illustrative

- The three directive candidates are a choice from brief 299's three, not a ranking; the weights 22 to 20 only place them after the rules.
- The repeat shows one case; the build time stamp difference in the bitstream says nothing about the placement.

## Known gaps

- See [the results README](../results/300_closure_place_directive/README.md#known-gaps-and-limits): one directive, one design, two builds, 2 threads; the closure search was not run against Vivado with the new candidates (a mocked runner only); the default-unchanged comparison against main is a script run, not a CI test; the 296 and 299 peaks are their READMEs' rounded 2.3 GiB.
- The report's checks of the review step (one reviewer pass) were made by the executor.

## Gotchas

- The gate verdict of `run_vivado.sh` is non-zero for this build because the routed WNS is negative at its clock (as in 299); the run itself is complete (`run.json` `exit_code` 0). `repeat_build.sh` therefore tests for `placement_id.json`, not the exit code. (The first try of the script stopped after build 1 for that reason; build 1 was collected and the script resumed with `FROM=2`.)
- `FDA_BUILD_CACHE=0` is needed for the second build, or the flow answers from the cache without running Vivado.
- The impl_directive key in the closure search's priors changed from `impl_directive` to `dir:<step>:<name>`; nothing produced that call before.
- Generated design folders (`designs/b299_pt_*`, `designs/b297_pt_*`) must be out of `designs/` for `test_144_verified.py`, `flow/lint.sh` and doccheck.

## Follow-ups for the planner

- A live closure-search run with `place_directives` set (a heavy slot, three more Vivado runs on a failing block) would show how often the three directives give a distinct placement and whether any helps; this brief did not run one.
- The repeat shows one directive; if more are to be trusted, one build each of `AltSpreadLogic_high` and `ExtraNetDelay_high` twice (about 6 and 12 minutes each) would cover the other two offered.
- Something could write the winning directive into the design's `build.yaml` through the Designer's change path; nothing does today.

## Course impact

- None.

## How to explain this in an interview

- A placer directive is a different search, not a seed, so I checked it repeats: the same directive built twice from scratch gave the same placement, routing and slack, which means a closure search can record "this directive" as a reproducible setting. I gave the agent the setting through the flow's own allowed list rather than a copy, and left the search's default candidates untouched, which I showed by comparing its output with the old code.
