# Brief 308: the gate re-evaluated on brief 307's stage-9 runs

Result: **on the saved reports of the five runs of brief 307 that reached the programming pause, the post-route CDC-margin gate (`post_route_bus_skew_met`) is false with the parser as it was and true with the fixed parser, in every run. Before, 90 to 138 chains per run failed the spec's MTBF gate only because Vivado wrote them as `> 1.8e+308 years`; after, none do.** The after column is a re-evaluation of the gate, not a new build: no Vivado, no model, no change to any threshold.

## What was run

`flow/gates._cdc_margin` on each run's own build directory (`bus_skew_route.rpt`, `mtbf_route.rpt`, the design's `spec.yaml` requirement of 1e9 years per chain), once with `flow/cdc_margin.py` as it was before the fix (commit 79143bab4) and once with the fixed file. Stage 5 and 6 columns use the stage machine's `exit_check` on the recorded `gates.json`.

| Run | Chains in report | Chains read as `>` | UNDEFINED (static) | Gate findings before | Gate findings after | `post_route_bus_skew_met` before | after | Stage 6 on the recorded gates (new rule) |
|---|---|---|---|---|---|---|---|---|
| p4_fir_dsp run 1 | 171 | 136 | 16 | 136 | 0 | false | true | fail |
| p5_async_fifo run 1 | 150 | 122 | 11 | 122 | 0 | false | true | fail |
| p5_async_fifo run 2 | 161 | 138 | 11 | 138 | 0 | false | true | fail |
| p6_glitchfree_mux run 2 | 126 | 120 | 4 | 120 | 0 | false | true | fail |
| p4_fir_dsp run 3 | 138 | 90 | 22 | 90 | 0 | false | true | fail |

The recorded gate is false in all five runs (`reeval.json`, `recorded_gate`), and no other post-route gate is false in any of them. The last column shows what the stage machine does with the recorded, false gate under the new rule: stage 6 does not accept it (before the fix it accepted it and the run went on). With the gate recomputed by the fixed parser, stages 5 and 6 both pass (`stage5_recomputed`, `stage6_recomputed` in `reeval.json`).

## Records

- `reeval.json`: the numbers above and the per-run detail.
- `reeval.py`: the script. 307's records were read only.
- Fixture of the parser tests: `flow/tests/fixtures/mtbf_308/p5_async_fifo_r1_mtbf_route.rpt` (Vivado 2026.1, xck26: 150 chains, 122 read as `>`).

## Known gaps and limits

- A gate re-evaluation, not a re-run of the agent: whether the runs would then have finished the programming pause cleanly is not shown, and nothing was run on a board.
- Five runs from one brief; the three designs differ in clocks and crossings but all use the default requirement.
- A `<` figure and a plain figure below the target were tested on a constructed report, not seen in these runs.

## Reproduce

```
python3 results/308_mtbf_parse_gate/reeval.py <path of the brief 307 worktree> > results/308_mtbf_parse_gate/reeval.json
```
(needs the 307 worktree's `runs/` directories; the report is [reports/308_mtbf_parse_gate_report.md](../../reports/308_mtbf_parse_gate_report.md)).
