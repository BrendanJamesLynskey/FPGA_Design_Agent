# Brief 300: the agent can set a placer directive, the closure search can try one, and a directive build repeats

Plain headline: **one directive build repeated exactly. `Explore` on brief 299's `igmp_join` base build, built twice with the build cache off, gave the same placement after place and after route, the same routing and the same routed WNS (-0.234 ns) both times, and the same as brief 299's own record of that build.** The result is for one directive on one design; the rule was written first (placement hash after place, placement hash after route, routing hash and WNS all identical). Agent sessions may now write `place_directive` in `build.yaml` (checked against the flow's own list), and the closure search can try three placer directives as candidates when asked to; with no directive asked for, the search offers exactly what it offered before.

Part `xc7a100tcsg324-1` (Nexys A7-100T), Vivado 2026.1, no board and no model run. Pre-registration, committed and pushed before any measuring build: [PREREG.md](PREREG.md) (no amendment).

## What changed

- **Agent access** (`agent/core/tools.py`, `agent/core/artefacts.py`): `place_directive` is in `BUILD_YAML_KEYS`, and both the file check at write time and `load_build_cfg` call `place_directive_error`, which calls `flow.prepare.place_directive`, so the allowed names are `flow/prepare.py`'s `PLACE_DIRECTIVES` and there is no second list. Tests ([agent/tests/test_300_place_directive.py](../../agent/tests/test_300_place_directive.py)): accepted values (`Explore`, `AltSpreadLogic_high`, `Default`), refused values (`AggressiveExplore`, `explore`, an injection string, a number), the key absent or empty (the build is as before), and a test that swaps the flow's list and sees the session follow it.
- **Closure search** (`agent/graph/closure_search.py`): `Features.place_directives`, empty by default, adds `impl_directive` (`step: place`) candidates from `PLACE_CANDIDATES`: `Explore`, `AltSpreadLogic_high`, `ExtraNetDelay_high`. Reason for the three: they are the ones brief 299 built on this part, all accepted and all giving placements distinct from each other and from the no-directive builds by brief 284's fingerprint; 299 measured no timing gain from any of them, so they are weighted 22 to 20, below the path rules, the named sets and the AMD sweep. Other names, including ones the flow accepts, raise `ValueError` (adding one is a deliberate edit with a reason). The recipe key was `impl_directive` for every call; it is now `dir:place:<name>` so three candidates do not collide (nothing offered it before). The 284/287 duplicate check is untouched: a directive that gives an earlier node's placement and routing is `duplicate_of` it, counts against the budget and is not kept (test `test_a_directive_that_gives_the_same_placement_is_dropped_as_a_duplicate`). The tournament (`flow/tournament.py`) already takes directive candidates through `impl_extra` (brief 287) and needed no change.
- **Default unchanged, shown:** the candidate list (recipe, arguments, weight, reason, in order) from the code at main (`20942c6ef`) and from this branch with no directive asked for are identical for 192 combinations of the features that drive the rules (WNS, hold slack, logic levels, fanout, routing share, utilisation), compared by running both ([compare_default.py](compare_default.py), record [records/default_unchanged.json](records/default_unchanged.json): 192 feature sets, 0 differences); and the existing closure tests pass (`test_216_closure_recipes`, `test_284_placement_fingerprint`, `test_248_pblock`, `test_62a`/`62b_closure`, with the pinned prompts available).

## Measured: the repeat

Two builds of `b299_pt_igmp_base_n1` (`place_directive: Explore`, margin 0, 134.286 MHz, 2 threads), one after the other in one heavy slot, build cache off, scope memory cap 4G. Records: [records/summary.json](records/summary.json), [records/summary.md](records/summary.md) (made by [summarise.py](summarise.py)), [records/builds/1](records/builds/1) and [records/builds/2](records/builds/2).

| Field | Build 1 | Build 2 | Equal | Brief 299's build of the same design |
|---|---|---|---|---|
| Placement hash after `place_design` and `phys_opt_design` | `1b2b8f330f29...` | `1b2b8f330f29...` | yes | `1b2b8f330f29...` |
| Placement hash after `route_design` | `1b2b8f330f29...` | `1b2b8f330f29...` | yes | `1b2b8f330f29...` |
| Routing hash | `256a8e4e2dce...` | `256a8e4e2dce...` | yes | `256a8e4e2dce...` |
| Routed WNS (ns) | -0.234 | -0.234 | yes | -0.234 |

By the rule written first: **repeatable** (all four equal). The full hashes are in the records. Both builds were fresh Vivado runs (`cache: fresh` in `run.json`), 354.3 and 334.3 seconds, build ID `1beb380d` for both. The two bitstream files are not byte-identical: they differ in three bytes of the header, where the file records the build's time of day (11:04 and 11:10); the file's other bytes were equal (not part of the rule; bitstreams are not committed).

## Measured: the peak memory, for the slot record

Scope anonymous peak 2317 and 2323 MiB (Vivado process RSS 2957 MiB; scope peak with page cache 3186 and 2562 MiB), under a cap of 4G and declared 3G. These two measured peaks, and the rounded peak that the READMEs of brief 299 and the register-pair brief before it state for their builds, are added to `_handoff/fpga_agent/resources/vivado_samples.csv`, which `vivado_peak.py` reads, so the script now gives `peak 3G` for the register-pair design and for `b299_pt_igmp` (it gave the default 4G). The rows for the earlier builds carry the rounded figure of their READMEs, not a monitor sample (the monitor had stopped).

## Known gaps and limits

- One directive (`Explore`) on one design, two builds, one machine, 2 threads. It shows that this build repeats, not that every directive repeats, nor that a build repeats at another thread count, on another machine or after a Vivado update. Brief 33 had shown 1, 2 and 4 threads giving the same result for the no-directive path on three designs; that was not repeated with a directive.
- The closure-search candidates are three names chosen from brief 299's three; none was shown to improve timing, and the search has not been run against Vivado with them in this brief (no live run was asked for). The test uses a mocked runner.
- The search takes the directives through `Features`; nothing sets `build.yaml` from a search result.
- The 192-combination comparison is a script run against a git ref (`compare_default.py`, ref `20942c6ef`), not a test that runs in CI (a test cannot hold the old code); the committed guard in CI is the test that the default has no `dir:` candidate and that adding candidates changes nothing else.
- The vivado_peak rows for the two earlier briefs' builds are their READMEs' rounded figure.

## Records

- [PREREG.md](PREREG.md): written and pushed before the builds.
- [repeat_build.sh](repeat_build.sh): the two builds in one slot; [summarise.py](summarise.py): the rule, applied to the records.
- [records/builds/1](records/builds/1), [records/builds/2](records/builds/2): per build `placement_id.json`, `timing_summary.rpt`, `timing_worst_setup.rpt`, `timing_summary_place.rpt`, `gates.json`, `run.json`, `place_directive.txt`, `prepare.json`, `utilization.rpt`, `time.txt`.
- [records/summary.json](records/summary.json), [records/summary.md](records/summary.md), [records/default_unchanged.json](records/default_unchanged.json) (made by [compare_default.py](compare_default.py)).

## Reproduce

Generate the design, run the two builds in one heavy slot, then summarise them and run the tests; each step needs the one before it. The commands, from the repository root:

```
python3 results/299_regpair_more_placements/builds.py gen                # writes designs/b299_pt_igmp_base_n1 (git-ignored; move the generated folders out of designs/ afterwards)
results/300_closure_place_directive/repeat_build.sh                      # heavy slot, about 15 minutes, Vivado 2026.1, cache off
python3 results/300_closure_place_directive/summarise.py
python3 results/300_closure_place_directive/compare_default.py 20942c6ef   # the closure search's default candidates against the code at main
python3 -m pytest agent/tests/test_300_place_directive.py flow/tests/test_299_place_directive.py   # no Vivado
```
