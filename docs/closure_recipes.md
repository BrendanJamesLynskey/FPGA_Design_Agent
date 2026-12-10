# Closure recipes and knowledge-guided closure search (brief 216)

Timing closure at stage 6 changes the implementation only by naming a **recipe** with typed parameters. A recipe is checked before it runs, produces
the Tcl from a fixed template, is checked again on its measured result, and is rolled back when the result is invalid or not better. Free-form Tcl,
scripts and constraint text are refused at stage 6. The order in which recipes are tried comes from the failing report, the knowledge bank's family
matrix and recorded past gains, and a small budgeted tree keeps the best checkpoint.

Code: [agent/graph/closure_recipes.py](../agent/graph/closure_recipes.py) (recipes, validators, renderer, guard),
[agent/graph/closure_search.py](../agent/graph/closure_search.py) (features, order, priors, search),
[flow/closure_recipe_run.py](../flow/closure_recipe_run.py) (Vivado runner), tests `agent/tests/test_216_closure_recipes.py`.
Measured results and what they do not show: [results/216_closure_recipes/README.md](../results/216_closure_recipes/README.md). Status: **opt-in and
not wired into the stage-6 loop by default** (see "Where it plugs in").

## The recipes

| recipe | level | parameters | what it does | documented in |
|---|---|---|---|---|
| `impl_directive` | impl | `step` (opt, place, phys, route, post), `directive` | one step's `-directive`; the values are the ones in `results/178_tournament/vendor_strategies.json` and the tournament menu | UG904 |
| `amd_strategy` | impl | `name` (33 measured AMD strategy sets) | the five directives of one AMD implementation strategy | read from Vivado 2026.1 by `flow.tournament strategies` |
| `impl_set` | impl | `name` (explore, extra_timing, extra_netdelay, aggressive, congestion) | the tournament's named directive sets (kept equal to `flow/tournament.py IMPL_MENU` by a test) | docs/tournament.md |
| `phys_opt_options` | post_route | `step` (phys, post), `flags` (fanout_opt, placement_opt, rewire, critical_cell_opt, dsp/bram/shift_register_opt, retime, critical_pin_opt, clock_opt, bram_enable_opt, hold_fix) | `phys_opt_design` option flags after placement or after routing; `hold_fix` only alone | UG904 |
| `fanout_replicate` | post_route | `nets` (at most 8 plain names) | `phys_opt_design -fanout_opt -force_replication_on_nets` after placement (Vivado 2026.1 refuses `-fanout_opt` after routing: measured) | UG904 |
| `max_fanout` | constraint | `nets`, `limit` (16 to 2000) | `MAX_FANOUT` on named nets before placement | UG903 |
| `retime` | synth | `where` (synth: `-retiming`; phys: `-retime`) | retiming | UG901, UG904 |
| `register_duplication` | synth | `method` (keep_equivalent, force_replication), `nets` | `-keep_equivalent_registers`, or forced replication | UG901, UG904 |
| `pblock` | constraint | `name`, `regions` (site ranges), `cells` | a pblock; refused if it overlaps another, mixes site types, or holds under 30 % headroom over the design's LUTs | UG903, UG949 |
| `synth_option` | synth | `option` (flatten_hierarchy, fsm_extraction, shreg_min_size, resource_sharing, retiming, keep_equivalent_registers, fanout_limit), `value` | one allowed `synth_design` option | UG901 |

**Not recipes, on purpose:** `set_clock_uncertainty` (a recipe that closes by moving the target is not closure; the flow's separate build.yaml
`timing_margin_ns` is taken off before routing), any timing exception (multicycle, false path, clock groups: those go through the exception check and the
spec), any new clock, `source`, `exec`. The renderer's output is scanned against an allow-list of commands and a forbidden pattern before it is returned
(`guard_rendered_tcl`); a stage-6 call carries `recipe` and `params` only (`guard_stage6_args`).

**Device families.** From the family matrix (`areas/toolflow.yaml`, `areas/design_goals.yaml`): `phys_opt_design` fanout, placement, rewire, retime and
DSP/BRAM register options are common to 7-series and UltraScale+; auto-pipelining and SLR-crossing optimisation need UltraScale or later and are **not
recipes** here. The SLR-only placement directives (`SSI_*`) are refused on a monolithic part. No rule here is stated for a family it was not measured or documented for.

## The validators

Before (``pre``): parameter types and ranges, the device family, no clash with what the plan already holds (a step with a directive takes no second one),
legal site ranges, net names that appear in the build's reports when they are known. After (`post_check`, on the measured result): the run finished; a
setup slack was parsed; **the clock period is unchanged**; hold slack did not become newly negative; LUT+FF grew by no more than 25 % over the parent; no budget newly exceeded.
Valid is not better: a valid candidate that does not beat its parent by more than the 0.05 ns placement noise (178) is rolled back. Rollback is returning
to the parent plan, which is immutable, and to the checkpoint the search kept; the `Journal` records every application, verdict and rollback.

## The order

`closure_search.order` builds the legal calls from (1) the failing report's path classes, (2) the family matrix (what is not offered is not generated) and (3)
recorded past gains per recipe, from the OTHER designs only, shrunk towards zero (`n / (n + 3)`). Rules lead; priors adjust (a prior gain of +0.25 ns
is worth 10 weight points):

| path class (from `worst_path.rpt` or the build digest) | first calls |
|---|---|
| hold slack negative | post-route `phys_opt_design -hold_fix` |
| a net with fanout of 100 or more on the path | `fanout_replicate`, `phys_opt` fanout and placement, `max_fanout` |
| 4 or more logic levels | `retime` in synthesis, AMD's retiming strategy |
| routing at least 55 % of the path delay | AMD's NetDelay_high and ExtraTimingOpt sets, wirelength-driven placement |
| utilisation of 70 % or more | the congestion sets |
| always | the performance sweep in the order the 178 evaluation found useful, the named sets, one post-route `phys_opt` pass |

**The `pblock` recipe is offered last (brief 248).** It is generated only when the features carry a latency-path definition from the design itself
(`fast_path_cells`: instance patterns; `fast_path_lut`: the LUTs those cells use; `pblock_columns`: legal SLICE columns and a start row on the part), never from
the failing report's cells. The region is the smallest whole-row range holding 1.3 x those LUTs (`closure_recipes.pblock_region`, the same rule `pre` applies).
Its weight (1.0) is below every other rule's, so the search tries it only after the sweep, and its reason cites the measurement: `results/248_pblock/`
(three designs, three arms, five placement settings of which **four were distinct**: `Default` and `Explore` gave the same result in every one of the nine design-and-arm groups, see "Placement fingerprints" below; out of context on the xck26; the pre-registered rule is in `PREREG.md`, the outcome in `decision.json`).
The measurement did not meet the rule, so the default stays: no committed build uses a pblock, and a design that has none is not changed
(`agent/tests/test_248_pblock.py` checks the generated lines against the Tcl of the real runs and that nothing else moves).

**The 248 study runner counts distinct placements (brief 290).** `python3 -m tools.pblock248.run_matrix <design>` writes the fingerprint of `flow/placement_id.py` for every run (the same
Tcl as the closure runner, `flow/placement_id.tcl`: a dump after place and one after the last step, kept as `placement_id.json` in the run folder) and ends with "N distinct placements of M runs".
A run whose placement and routing fingerprint equals an earlier setting's of the same design and arm (earlier = `SEEDS` order) is recorded as `duplicate_of` that setting. Different arms are never
compared: arms B and C hold a pblock, so they differ by construction. The budget rule is the closure search's and the tournament's: every run is still made, a duplicate uses its share of the
budget and is not a separate placement. A failed run, or a run without a fingerprint, is never a duplicate. `tools.pblock248.collect` copies `placement_id.json`, adds `fingerprint` and
`duplicate_of` to `runs.json` and `summary.csv`, and adds a `distinct` block to `decision.json` per arm, per design and overall; the registered decision rule is applied to the same rows as before.
The recorded 45 runs carry no fingerprint and were not re-run or edited ([results/248_pblock](../results/248_pblock/README.md) keeps its brief 284 note as the retro-count). Checked with a mocked runner
(a duplicate, all distinct, a failed run), no Vivado: [agent/tests/test_290_pblock_fingerprint.py](../agent/tests/test_290_pblock_fingerprint.py).

The thresholds are first values chosen before the measurement, not fitted; they change only with a dated note and a measurement.

## The search

`closure_search.search(root_outcome, features, ctx, runner, budget=6, beam=3, margin=...)`: the root is the build the loop already has (not counted as a run).
Level 1 runs the best-ranked calls from the root, one at a time (up to `beam` of them); level 2 adds the next compatible call to the best node so far; a plan that
already ran is not run twice; a call whose synthesis checkpoint is not available costs no Vivado run. It stops when timing is met with the margin, when the budget is spent,
when no further recipe applies, or **before any run when the failing slack is worse than -1.5 ns** (no recorded directive or option sweep gained more than 0.69 ns; that
design goes back to the RTL loop of `closure.py`).

## Placement fingerprints: when two settings are the same placement (brief 284)

Placer directives can give **bit-identical** placements on a design (the decoder lane found it on 4 December 2026; brief 284 measured it, [report](../reports/284_placement_fingerprint_report.md),
[results/284_placement_fingerprint](../results/284_placement_fingerprint/README.md)). A second setting that gives the same placement is not new evidence, and in a search it is a wasted run. So every run now records a **fingerprint**:

* **What is hashed.** After `place_design` (after `phys_opt_design`) and again after `route_design`, `flow/placement_id.tcl` writes one line per placed primitive cell (`C <cell> <site> <BEL>`) and, after routing, one per
  routed net (`N <net> <route string>`), plus the setup WNS of the worst path. `flow/placement_id.py` hashes the lines independently of their order (the line hash of `flow/result_hash.py`), writes
  `placement_id.json` (placement hash, routing hash, cell and net counts, WNS, seconds to dump and to hash) and removes the dump. The full flow does it in `flow/build.tcl` (the record is added to `run.json`),
  the ip characterisation in `flow/ipchar.tcl` (`<job dir>/placement_id.json`; the char JSON is unchanged), the closure runner in `flow/closure_recipe_run.py` (the outcome carries `placement_id` and
  `fingerprint`), the managed-placement runs in `flow/managed_placement_run.tcl`.
* **Same placement, same result.** `python3 flow/placement_id.py same <run-a> <run-b>` (exit 0 same placement, 1 different, 2 cannot tell) says *same placement and routing*, *same placement, different routing* (a route
  directive on one placement is a second routing, not a second placement), or *different placement*. `distinct <run> ...` counts distinct placements (`--by result`: distinct results).
* **In the search.** A node whose placement-and-routing fingerprint equals an earlier node's is recorded `duplicate_of: <node>`; it is not a new result (it cannot be kept or become the best, and does not fill a beam place). **It
  still counts against the budget**: the Vivado run was spent, so the budget bounds cost, not the number of distinct results (the other choice would let a search whose settings all collapse run without limit). The search result
  reports `duplicates`, `distinct` (distinct results) and `distinct_placements`. A node with the same placement but different routing is `same_placement_as`, and counts as a result. A run with no fingerprint is never a duplicate.
* **Counting placements.** "N placements" anywhere in the flow or the docs means N distinct fingerprints. The managed-placement evidence (`flow/managed_placed.py`) records `placements_distinct` next to `placements_tried`, and the
  `built` trust needs two *distinct* placements when the fingerprints were recorded (older evidence without them keeps the count tried).
* **What a fingerprint cannot show.** A different hash proves a different placement (a different site for at least one primitive), not a meaningfully different one. An identical hash proves an identical placement, not that the
  design's behaviour is equal (it is: same sites, same routes, same netlist). Records made before this brief have no fingerprint; their identity is judged only from reports, as a hint (`results/284_placement_fingerprint/retro_count.py`).
* **In the tournament (brief 287).** `flow/tournament.py` records the same fingerprint on every implementation run and applies the same rule: a candidate whose fingerprint equals an earlier entrant's is `duplicate_of` it, counts against the budget, is not ranked and is not carried into the top k ([docs/tournament.md](tournament.md)).
* **Cost.** Measured in the report (seconds to dump and to hash per design size). The routing lines dominate: the build flow writes them after routing; see the report for the size at which that stops being cheap.

## Placer-directive candidates (brief 300)

`Features.place_directives` (default empty) asks the search to try `place_design -directive <name>` as one more candidate. Only three names are offered
(`closure_search.PLACE_CANDIDATES`): `Explore`, `AltSpreadLogic_high` and `ExtraNetDelay_high`, the three brief 299 built on `xc7a100tcsg324-1` and found to
give placements distinct from each other and from the no-directive builds. Each is the `impl_directive` recipe with `step: place` (key `dir:place:<name>`), weighted
22 to 20, below the path-class rules, the named sets and the AMD sweep, so it is tried after them; a name outside the three raises `ValueError`. **What a user
could guess wrong:** (1) with the default the candidate list is exactly the list it was before this brief (192 feature sets compared with the code at main: identical
recipe, arguments, weight and reason); (2) a directive is not a seed and brief 299 measured no timing gain from any of them, so these are further placements to
try, not a better first choice; (3) the duplicate check of brief 284 applies unchanged: a directive that gives the placement and routing of an earlier node is
marked `duplicate_of`, counts against the budget and is not kept; (4) the candidates reach the search through `Features`, not through `build.yaml`: the
`place_directive` key of `build.yaml` (the full flow's `place_design`, agent sessions may now write it, checked against `flow/prepare.py`'s `PLACE_DIRECTIVES`)
is a separate path and the search does not write it.

**Measured on the real part (brief 303).** Built through the search's own runner on two designs that miss timing (`fir16` at 4.0 ns, `udp_tx` at 6.5 ns; `xc7a100tcsg324-1`, one build per arm), against the no-directive build and by a rule fixed first (better by more than 0.1 ns and a distinct placement): `ExtraNetDelay_high` helped on both (0.325 and 0.110 ns), `AltSpreadLogic_high` on one (0.217 ns on `fir16`, a tie on `udp_tx`), `Explore` on neither; 3 of 6 cells help, none hurts, no placement was a duplicate, and no build met timing. `AltSpreadLogic_high` and `ExtraNetDelay_high` each repeated exactly on `udp_tx` (same placements, routing and slack). **What a user could guess wrong:** (1) the directives are not ranked by this evidence: the code tries `Explore` first, `ExtraNetDelay_high` last, and ranks all three 13th or later, so a default search (budget 6, beam 3) never runs one; (2) a root slack worse than -1.5 ns ends the search before any candidate, which is the case for `fir16`; (3) the named set `extra_netdelay` contains the same placer directive with others and was not compared here, so the duplicate check may drop the directive; (4) `ExtraNetDelay_high` costs about 3 to 4 times the no-directive run time. Records: [results/303_closure_directives_live](../results/303_closure_directives_live/README.md).

**Weights checked against the named set (brief 305).** The named set `extra_netdelay` already contains `place ExtraNetDelay_high`. Built on the same two designs, it gave a placement distinct from the bare directive's but almost the same slack (0.017 ns worse on `fir16`, 0.002 ns worse on `udp_tx` at 6.5 ns), so by the rule fixed first (the bare directive must win by more than 0.1 ns) the weights were not changed. On `fir64` at 8.0 ns, a small miss, the bare directive gained 0.084 ns over no directive, under the 0.1 ns margin. One build per arm, three designs ([report](../reports/305_directive_weights_report.md), [results](../results/305_directive_weights/README.md)).

## Where it plugs in

Stage 6 today is the RTL-edit loop (`agent/graph/closure.py`, `closure_playbook.py`); there is no free-form Tcl tool in stage 6 (`test_stage6_has_no_tool_that_takes_tcl`).
The recipe search is the implementation-level step that belongs before an RTL edit: the playbook's `t_impl` entry ("implementation directives or strategies") is
still `phase="later"`. This brief builds the recipe layer, its guard, the search and the Vivado runner and measures them on recorded post-synthesis checkpoints.
It does **not** change a prompt, a gate or the default flow, so no request golden or prompt pin changes. Wiring `closure.graph_stage` to call the search first
(and the Designer or controller to choose recipes through a tool whose schema is `recipes.menu_text()`) is a follow-up that needs its own prompt change and golden.

## Part 3 (scoped, not built): a RapidWright post-route ECO stage

Plan, for the planner's go. **Not built here**, as the brief says: parts 1 and 2 did not show a gain that justifies it (results README).

* **What it is.** A stage after `route_design`, before the stage-6 gates: read `post_route.dcp` with RapidWright (the 100 and 102 work already reads and writes
  Vivado 2026.1 checkpoints for K26 and Artix-7: `flow/rw/*`), apply typed ECO steps to the worst endpoints' nets (rip-up and re-route with RWRoute on the critical nets,
  replication of a high-fanout driver, re-placement of one cell into a better site), write the checkpoint, let Vivado verify it.
* **Typed, like the recipes.** ECO steps are named with typed parameters and validators (net names from the report, site legality from the device model, a cap on the number of cells moved); no free-form
  Java or Python is accepted. PACT (2608.23602, FPT 2026) reports that typed Vivado and RapidWright skills with evidence-gated cases reached +22.30 % Fmax geomean on 35 UltraScale+ checkpoints at $0.16 per
  checkpoint, against +9.78 % for a free-form agent and +15.14 % for DATuner (211 landscape study; abstract-level reading, numbers are theirs).
* **The equivalence check.** For a place-and-route-only change: the logical netlist before and after must be identical (`write_edif` of both, compared ignoring placement attributes), Vivado `report_route_status` must show no routing
  errors, `report_drc` and `check_timing` must be clean, and timing is re-run by Vivado, never taken from RapidWright. For a change that touches logic (replication of a driver): `eqy` on the pre and post netlists (the
  102 work: eqy proved a 16-bit block in seconds and did not finish 32 or 64 bits in 120 s, so the replication case is limited to small cones, and is refused beyond them).
* **Comparison with PACT's numbers.** On the FPL'26 Agentic FPGA Backend contest harness (AMD/Xilinx, public starter repo, five finalists; methods not read in 211). Needs: the harness and its checkpoints
  (licence check first), UltraScale+ parts (our K26 flow covers xck26), the same Vivado version. Our numbers would be the geomean Fmax gain over the harness baseline per checkpoint, runs used and cost.
  The comparison is not made here and no PACT number is claimed as ours.
* **Estimate.** 3 to 5 working days of one executor for the typed ECO steps, the equivalence gate and tests; 10 to 20 Vivado checkpoint reads and re-timings per design (a few minutes each on K26,
  one heavy slot at a time); about $5 to $15 of model cost if an LLM chooses among the typed steps (a deterministic controller needs none). Risks: RapidWright's `RWRoute` on a design Vivado routed can
  leave Vivado unable to re-route (100: Artix-7 WNS -5.398 before, -5.36 after, i.e. the gain was small there); the 7-series support is thinner than UltraScale+; PACT's anonymous repository may not be reproducible.
* **Go/no-go rule proposed.** Build only if the recipe search leaves designs failing by a small, route-bound margin (the results README says how many did), since a post-route ECO addresses exactly those.
