# Brief 284 report: know when two "placements" are the same placement

Plain headline: **placer directives sometimes give the identical placement, so "N placement settings" is not "N placements". On two ip blocks, five of six and four of six runs were distinct placements; in the recorded studies, 248 had four distinct settings of five in every group (Default = Explore) and 178's sets had 6 to 10 distinct of 10 per synthesis. No conclusion flips; the 178 "AMD equals ours" reading is weakened. Every run now records a fingerprint, and the closure search treats a repeat as a duplicate.** Details and tables: [results/284_placement_fingerprint/README.md](../results/284_placement_fingerprint/README.md).

## Done

- `flow/placement_id.tcl` + `flow/placement_id.py`: hash of the sorted (cell, site, BEL) list after placement and after routing, plus the (net, route) hash, cell and net counts and WNS. Called from `build.tcl` (record in `run.json`), `ipchar.tcl` (minimal: one `source`, two calls; plus one `record` call in `ipchar.py`), `managed_placement_run.tcl` and the closure runner. CLI: `record`, `show`, `same` (exit 0/1/2), `distinct`.
- Closure search: `duplicate_of` / `same_placement_as`, result fields `duplicates`, `distinct`, `distinct_placements`. Recommendation, implemented: a duplicate still counts against the budget (the run was spent) and is not a result, cannot be best, does not fill a beam place.
- Counts: managed-placement evidence `placements_distinct`; trust needs two distinct placements when recorded. Docs: `docs/closure_recipes.md` (new section, 248 count corrected), `docs/managed_projects.md`, `docs/tournament.md`. Notes added to the 178 and 248 result READMEs; no old result edited.
- Measured (Vivado 2026.1, xc7a100t, OOC): udp_tx 5 distinct of 6 runs; fir16 4 of 6 (ExtraNetDelay_high = ExploreWithRemap + ExtraNetDelay_high); repeated default identical on both. Cost: 27 s of 490 s on the largest block (20741 cells), under 3 % on slow runs.
- Retro-count: see the results README (248, 178, 178d, 216, 102).

## How it was verified

- `pytest agent/tests/test_284_placement_fingerprint.py agent/tests/test_216_closure_recipes.py agent/tests/test_102_stage2.py` (18 new tests: Tcl present and called before routing, order independence and equality with brief 33's hash, record/same/distinct, guard refuses other `source`, mocked-runner duplicate handling including budget and beam, runner records the fingerprint, trust rule). Full suites: see the PR's CI.
- Vivado runs: 13 place-and-route runs and 3 synthesis runs, records in `results/284_placement_fingerprint/records/`; WNS of the default runs matches the recorded ip characterisation (+0.005 and -4.532 ns).

## What is illustrative

Two blocks, one run per setting: occurrence of duplicates, not their rate. The retro-count is from reports (hints). The fir64 timing used 8 ns (4 ns was stopped before it ran: too slow to be worth the slot).

## Known gaps

- The tournament (`flow/tournament.py`) does not record fingerprints yet; docs say so. The 248 and 178 runners are unchanged.
- Route dump size for a 36k-LUT design is untested (tens of MB expected).
- The brief's declared peak of 2G was too low for the 12k-LUT block (log peak 2.99 GB); slot declared 4G.
- `build.tcl`, `ipchar.tcl` and `managed_placement_run.tcl` changes were exercised in the closure runner and the ipchar-like flow only through the shared proc; a full `build.tcl` run was not made (no Vivado full-flow run in this brief).

## Gotchas

`guard_rendered_tcl` forbade `source`; now allows exactly `flow/placement_id.tcl`. A route-only change is `same_placement_as`, not a duplicate. A different hash proves a different placement, not a meaningful one.

## Course impact

None (a tool and measurement note; no lesson states a placement count).

## Follow-ups for the planner

1. Record the fingerprint in `flow/tournament.py` and skip sets equal to an earlier one (needs a tournament change and a re-run budget).
2. Wire the search's `distinct` into whatever reports "runs used" (216 evaluation tooling).
3. Consider the decoder lane's "two placements" claims: count with `placement_id.py distinct`.
