# Brief 307 report: the three failed pilot designs, re-run through the Claude Code arm

Plain headline: **5 of 9 runs on the three designs that failed every run in brief 209 reached a bitstream and the pause for the programming approval (p4 FIR 2 of 3, p5 async FIFO 2 of 3, p6 clock mux 1 of 3), against 0 of 9 in 209 and 1 of 8 in 224's second arm; this is now against then, not a controlled comparison, because the harness, the agent and the knowledge bank all changed.** None of the 5 is clean: the flow's own final gate record fails one gate in every one of them, because a parser reads the report text "> 1.8e+308 years" as a low failure interval (a fault in the checker, not in the designs), and the stage machine continued past that failure.

Interview note: the three designs that cut off or stalled before now mostly build, because replies are no longer cut and the flow's constraint and run-limit repairs landed; what still stops runs is the frozen architecture file (a run cannot amend its own plan) and gates that send a fix to the wrong stage.
How to say it: "five of nine, one draw each, nothing on a board; the other four stopped on a plan that could not be changed and on two constraint problems; and the five that built all trip a gate that is itself wrong."

Executor: Sonnet 5.5, 2026-12-09 to 2026-12-10 (stamps from `date`). Branch `b307-ccpilots` from main `3646fbb39`. Not merged. The agent was not changed.
Results: [results/307_failed_pilots_cc/README.md](../results/307_failed_pilots_cc/README.md). Pre-registration: [PREREG.md](../results/307_failed_pilots_cc/PREREG.md), committed 2026-12-09 22:47 UTC (fa6ac00d6) before the first run.

## Done

1. Pre-registered 9 runs (p4, p5, p6 x 3, one at a time, order fixed), the settings, the pinned CLI, the stop classes, the infrastructure rule and the usage rules; one smoke turn (not scored) confirmed `apiKeySource: none` and endpoint `claude_code` before the first run.
2. Ran all 9 through `--harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code` on the subscription, each in its own heavy slot (slot 2 for 6 runs, slot 1 for 3; p6 run 1 waited for a slot about 10 minutes; Vivado declared 6G), 2026-12-09 22:48 to 2026-12-10 15:23. No run was an infrastructure failure, so none was re-run.
3. Recorded every run (derived by `record_run.py`), diagnosed the 4 that did not reach stage 9 and the gate record of the 5 that did, grouped the causes and ranked generic fixes below. No agent change.

## Results

| Design | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| p4_fir_dsp | stage 9 pause, WNS 0.893 ns, 13 DSP | stopped: plan against build resources (other) | stage 9 pause, WNS 0.515 ns, 17 DSP |
| p5_async_fifo | stage 9 pause, WNS 2.88 ns | stage 9 pause, WNS 2.70 ns | stopped: constraints |
| p6_glitchfree_mux | stopped: design standards | stage 9 pause, WNS 3.72 ns | stopped: constraints (wrong owner) |

Per-run detail (visits, wall time, Vivado peak, plan cost, usage before and after, key source) is in the results README. Cut-off replies: 0 in all 9. Wall time 42 to 136 min per run. Plan cost estimate 6.58 to 13.21 USD per run, 90.35 USD in total (Claude Code's estimate, not a bill). Weekly usage 32 % to 46 % across the nine runs (14 points, shared with other sessions). `apiKeySource` was `none` (OAuth login) in every call of every run; all model calls had endpoint `claude_code`.

## Stop-cause groups

| Group | Runs | Cause |
|---|---|---|
| Frozen architecture file cannot be amended downstream | p6 r1, p4 r2 | the fix needed a change to `architecture.yaml` (declare the clock mux; correct the predicted resource ranges); the write was refused, the failure was routed to stage 2 and the stage 2 limit ended the run |
| Block-RAM asynchronous FIFO not handled by the flow's CDC constraint step | p5 r3, p4 r2 (contributing) | `xpm_cdc: FIFO ...: no RAM clock or output pins found` (`flow/xpm_cdc.tcl:119`) when the FIFO maps to a block RAM; the agent reverted to distributed RAM or ran out of visits |
| Gate sent to the wrong stage | p6 r3 | RPT-LL-02 paths fixed in the XDC were routed to the RTL stage (`agent/graph/stages.py:388`) and burned its visits |
| Spec port name against board file name | p5 r3 (contributing) | `clk25` in the spec against `clk_25` in the board file; checks FDA-CON-7 and FDA-CON-8 refuse either (`agent/core/constraints.py:199`) |

## Diagnosed items from the five runs that reached stage 9 (separate, not fixed here)

### A. The MTBF parser reads "> 1.8e+308 years" as a failure
- **What:** all 5 stage-9 runs end with a final `gates.json` that fails `post_route_bus_skew_met`. Every gate-level finding behind it (90 to 138 per run) is `CDCM-MTBF-LOW` with the text "> 1.8e+308 years". That text is the report's cap for a chain with no measurable failure rate, not a low value.
- **Where:** `flow/cdc_margin.py:168`: `_years()` matches `^\s*([\d.eE+-]+)\s*(year|...)` and so returns `None` for text that starts with `> `. At `flow/cdc_margin.py:422` to `:424` a chain whose years are `None` and which is not "static" (toggle rate zero or settling infinite) becomes `CDCM-MTBF-LOW`; the gate is `flow/gates.py:892`.
- **Reproduce:** `python3 -c "from flow.cdc_margin import _years; print(_years('> 1.8e+308 years'))"` prints `None`; the same call on `1.2e+20 years` returns a number.
- **Evidence:** `final_gates_json` in each stage-9 `run_record.json` and `build/base/gates.json` of the run (not committed; the findings are summarised in the record).

### B. The stage machine advanced past a failed gate, and nothing later re-checks it
- **What:** in all 5 runs stage 5 (implementation) ended not passed (`gates_last.implementation = false`; trace `stage_end ... passed: false`) and the run still reached stage 9, with the gate left failing.
- **Where:** a failure at stage 5 is classified `timing` and routed to stage 6 (`agent/graph/stages.py:413` to `:414`, `route_failure` at `:367`). Stage 6 then judges only `setup`, `hold` and `pulse_width` (`_ROUTE_RULES`, `agent/graph/stages.py:114`, used at `:327` to `:328`); stage 7 judges only `power_junction_ok` (`:149`), stage 8 only `drc_clean`, `cdc_no_critical`, `methodology_no_critical` (`:150`). `post_route_bus_skew_met` is in none of those sets, so after the route-back no stage owns it and the run moves on with it failing.
- **Effect:** if item A had been a real failure, it would have passed unseen to the stage 9 pause. "Reached stage 9" therefore does not mean "every gate passed", which is why the headline says so.

## Ranked generic fixes (recommendations only)

1. **Fix `_years()` (item A).** Parse a leading `>` (and treat a value above the cap as "no measurable failure rate"), with a test on the report's literal text. One line; clears the only failed gate in 5 of 5 stage-9 runs. Check whether the same text also appears in Quartus parsing.
2. **Make the stage gates cover the whole stage they route from (item B).** Either give the closure stages the full post-route set (including `post_route_bus_skew_met`) or fail the run at stage 9 when the build's `gates.json` is not clean. Today a gate can fail forever without anyone owning it. Affects every design.
3. **A change path for the frozen architecture.** Let stage 2 or 4 raise a finding that routes to stage 1 to amend `architecture.yaml` (a `clock_muxes` declaration, a predicted-resource range) with the approval step kept, instead of a refused write and a visit-limit stop. `agent/graph/stages.py:405` already routes some architecture findings; extend it to the standards and resource gates. Would have cleared both p6 r1 and p4 r2 at their gate (not shown to complete the run).
4. **Constrain a block-RAM asynchronous FIFO in `apply_xpm_cdc_constraints`** (`flow/xpm_cdc.tcl:119`): find the RAMB18/36 clock and output pins, or skip the RAM-pin step with a documented reason. Two of the four stopped runs met this; any design with a deep FIFO will.
5. **Route a report-gate failure by its fix, not always to the RTL** (`agent/graph/stages.py:388`): a path whose requirement is 0 ns because of clock propagation, or any gate whose message names an XDC fix, goes to constraints. Saves stage 2 visits.
6. **Accept the board's port name as an alias for the spec's** (`agent/core/constraints.py:199`), or tell the agent which name the board file uses before it writes the top.

## How it was verified
- Every number is in `results/307_failed_pilots_cc/<design>/run<k>/run_record.json`, derived from the run's own `summary.json`, `claude_code_calls.jsonl`, `model_calls.jsonl`, the build's `timing_summary.rpt`, `utilization.rpt`, `gates.json` and `run.json`, and the script's log. Run-record leak test (`agent/tests/test_99_prompts.py` against the pinned prompts, 30 passed) before the first push of records.
- The CLI version was checked against the pinned copy before each launch (no PREFLIGHT_FAIL); the pinned file's SHA-256 is in the PREREG.
- The `_years()` result is reproducible with the one-line command above.

## What is illustrative
The nine runs are single draws. WNS, resources and the plan cost are those of one build per run. Stop classes are the executor's reading of the run's `summary.json` and last messages, not a scored label.

## Known gaps
- Nothing on hardware; the five bitstreams were not programmed.
- Whether the five stage-9 designs pass once item A is fixed was not measured.
- V3 verification untested (V2, as in 209). Only the last Vivado build of each run is kept in its `run.json`, so the Vivado peak is that build's.
- Claude Code's estimate is not a bill; the weekly percentage is shared with other sessions.

## Gotchas
- The run script's usage log reads the weekly percentage from `usage_check.sh` (about 20 s); the "after" reading of one run is the "before" reading of the next, so the two columns overlap by design.
- The first two attempts at deriving a record picked the wrong run directory (the newest rather than the one holding the design); the records were redone from the run directory named by the design and the wrong ones deleted before commit.

## Course impact
None. No lesson changes: nothing here is a new measured fact about the flow beyond the two diagnosed items, which are recommendations until a fix is made.

## Follow-ups for the planner
- Brief for items A and B together (they are small and generic); then re-measure the five stage-9 runs' gate record by replay on the stored `gates.json` inputs, which needs no new agent run.
- Brief for the architecture change path (fix 3) and the block-RAM FIFO constraint (fix 4): together they address 2 of the 4 stops each.
- A fresh 9-run set after those fixes would be the comparison this brief cannot make.
