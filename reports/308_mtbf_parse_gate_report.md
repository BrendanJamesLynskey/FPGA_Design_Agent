# Brief 308 report: read "> N years" MTBF figures, and stop a failed implementation gate reaching the programming pause

Plain headline: **two faults, both fixed. (1) The synchroniser-MTBF parser could not read Vivado's `> 1.8e+308 years`, so every such chain counted as "no figure" and failed the spec's MTBF gate, which fails `post_route_bus_skew_met`. (2) A stage-5 failure on any gate other than setup, hold and pulse width went to stage 6, whose exit check reads only those, so it passed and the run moved on to the programming pause with the gate still false. On the five saved stage-9 runs of brief 307, the gate evaluation re-run on their own reports fails 90 to 138 chains before the fix and none after; all five pass.** Table and script: [results/308_mtbf_parse_gate/README.md](../results/308_mtbf_parse_gate/README.md).

## Done

- `flow/cdc_margin.py`: `_years` reads a leading `>` or `<`; new `_bound`; `parse_mtbf` records `mtbf_bound` on each chain and `overall_bound`; a `>` figure counts as at least its value, a `<` figure never shows the target met; findings carry `bound`. No threshold changed. `flow/mtbf.py` already read the `>` form (no change).
- `agent/graph/stages.py`: the stage-6 exit gate (`timing`) now reads every `post_route` gate except the ones stage 7 (`power_junction_ok`) and stage 8 (`drc_clean`, `cdc_no_critical`, `methodology_no_critical`) own. A stage-6 failure that names a bus-skew gate is classified `constraints` and routed to stage 3 (before it fell to `rtl`, stage 2). Docs: `docs/cdc_margin_method.md` section 4a, `docs/methodology.md` stage 6 row.

## Cause of each fault

1. `flow/cdc_margin.py:167` (`_years`, before the fix): `re.match(r"\s*([\d.eE+-]+)\s*(year|...)")` has no place for `>`; the value became None; `evaluate` (about line 421) treats None as a miss unless the chain is static (zero toggle rate or infinite settling), and the spec's default requirement (1e9 years per chain) makes that level `gate`.
2. `agent/graph/stages.py:326-328` (before the fix): stage 5 (`stage_post_route`) reads every post-route gate, fails, and `classify` returns `timing` (line 462), so `route_failure` goes to stage 6. Stage 6's gate `timing` read only `_ROUTE_RULES` plus the exception and I/O gates, so it passed on the same gates record. Stages 7 and 8 read their own gate names only; stage 9 reads only the `bitstream` stage's gates. Nothing after stage 5 read `post_route_bus_skew_met` again, which is why `summary.json` shows `implementation: False` next to later stages `True` and the run reached the pause.

## What a false final gate does now

It goes back to the owning stage under the visit counter. Stage 5 fails and goes to stage 6, as before (the loop table is unchanged). Stage 6 now fails on the same gate until the gate is true, and a bus-skew or CDC-margin failure is routed to stage 3 (constraints), where `set_bus_skew`, `set_max_delay -datapath_only` and clock groups are owned. If the repair does not work, the run stops when the stage's visit limit is used (`visits_per_stage`), with the failing gate named in the stop text, which is how every other gate behaves. Power and DRC gates are unchanged: they stay with stages 7 and 8.

## `post_route_bus_skew_met` is the same cause

In all five runs it is the only false post-route gate (`other_false_post_route_gates` is empty in `results/308_mtbf_parse_gate/reeval.json`), the gate is the result of `cdc_margin.evaluate` (`flow/gates.py:883`), and every gate finding in those runs is `CDCM-MTBF-LOW` on a `> 1.8e+308 years` chain. No bus-skew violation (`CDCM-SKEW-VIOL`) is present. The same cause, not a separate one.

## How it was verified

- Tests first, committed failing on main's code: `3bf3e87f3` (`flow/tests/test_308_mtbf_bound.py` on the real report of 307's p5 run 1, `agent/tests/test_308_route_gate.py`). After the fix: both pass, with the 105A, 144, 16, 189, 207, 251, `test_stages` and 216 files (200 tests).
- Re-evaluation on 307's saved reports, no Vivado and no model: `python3 results/308_mtbf_parse_gate/reeval.py <307 worktree>`; before is `flow/cdc_margin.py` at the commit this branched from. Table in the results README.

## What is illustrative

The five runs are brief 307's stage-9 runs; nothing here is a held-out score. The "after" is the gate evaluation only, not a new run: the stage machine was not re-driven end to end, and a repair loop at stage 6 or 3 has not been run live.

## Known gaps

- A chain whose figure is UNDEFINED with a non-zero toggle rate and finite settling still fails the gate (unchanged, intended). All 64 UNDEFINED chains in the five runs are static (zero toggle rate or infinite settling), so none produced a gate finding.
- `flow/mtbf.py` records no bound kind (it already read `>` as the value).
- Stage 6 is now stricter for runs that arrive from stage 5 failures on gates other than timing; no recorded run passed such a failure for a good reason.

## Gotchas

`> 1.8e+308 years` means "above the tool's range", not a figure; reports print the bound. Stage 5 routes everything to stage 6 by design, so the exit check of stage 6 must read what stage 5 read.

## Course impact

None (no lesson states the parser or the stage-6 gate).

## Follow-ups for the planner

1. Re-run 307's three designs (stage 9 reached) after merge: the runs that stopped at stages 2 and 3 for other causes are unaffected.
2. 307's records stay as recorded (gate false); the table here is the re-evaluation, not a replacement.
