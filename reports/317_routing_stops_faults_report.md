# Brief 317 report: failures routed to their owner, truthful stop records, machine faults counted apart

Plain headline: **a mixed failure is now routed line by line to the earliest stage that owns a cause (310 p6 r3's failure stays with the constraint stage instead of going to a used-up RTL stage), a route to a stage with no visits left stops the run and says so, the stop text names the gate and line that failed, model usage, rate, overload and hang faults and low-memory refusals stop the run as machine faults with no visit counted, and a later passing gate supersedes an earlier false in `gates_last`.**

Executor: Sonnet 5.5, 2026-12-14. Branch `b317-routing` from main `3807fa7b2`. Results: [results/317_routing_stops/README.md](../results/317_routing_stops/README.md). No board, no Vivado run, no model run.

## Done

- **Tests first:** `agent/tests/test_317_routing_faults.py`, commit `5b3cac8e6`: 21 of 23 failed on main (the two that passed guard the unchanged paths).
- **F4 (routing).** `stages.classify` joined all lines and returned on the first matching rule, so one `report gate RPT-` line decided the owner of everything. Now `route_lines` classifies each line on its own (the report-gate rows are one finding and share a cause, as are the resource rows), and `classify` returns the cause of the earliest stage that owns any line; of two lines for the same stage, the one that names a cause. Every line stays in the failure the next visit sees, and the history entry records `routed_by_line`. `_advance_core` now checks the target's visits after the loop reset: a target with none left stops the run (`route_exhausted_stop`, `stop_detail.kind: route_exhausted`) naming the failing stage, the owner stage, its used and allowed visits and the owner's lines. Also in F4: a `model contract:` line is never routed to the clarifier on the words `model` and `spec`.
  - Behaviour change to note: brief 309's test asserted that a stage 2 failure of an architecture-declaration finding plus an RTL finding goes to the RTL first. Under this brief's rule (earliest owner) it goes to stage 1 with both lines; I changed that assertion (`test_309_stop_causes.py`). Stage 6 with both a setup and a bus-skew line now goes to stage 2 (earlier) not stage 3.
  - Not done (PLAUSIBLE items of F4 that the brief does not name): stage 8's plain DRC/CDC failure still retries itself; stage 9 `bitstream` text still goes to stage 6; `classify` still never returns `impl`.
- **F5 (stop text).** `stop_diagnosis` read `sig`, `owners` and the simulate evidence, which only the stage 2 gate writes. The gate now returns `fail_stage`; for any other stage the stop uses the gate's own `fail_gates` and `fails`, claims no role and no assertion, and adds the failing line; `stop_detail` has `kind: visit_limit`, `failing_line` and `failed_stage`. A gate that "did not run" now says why (no such stage in the gates record, or not marked run).
- **F6 (machine faults).** New `agent/core/model_faults.py`: an error reply that is a usage limit, a rate limit or overloaded, and a call that timed out with no model output at all, raise `HarnessFault` from the arm with `cause` `model_usage_limit`, `model_rate_limit`, `model_overloaded`, `model_timeout`. The visit is given back (`visits_charged 0`), the run stops at once and names the fault; the call record carries the fault. The login word-match no longer fires on those replies. Low memory: `flow/run_vivado.sh` exits 69 (`LOW_MEMORY_EXIT`) with the same message; `vivado_busy` recognises it (`kind: low_memory`), waits, records and gives up as for brief 314's 75, with status `refused: low memory`, and the stop cause is `low_memory`; the summary's `vivado_busy` entry gains `low_memory`. `FDA_VIVADO_MAX` is in `ENV_KEEP` (no limit changed).
  - Limit: a timeout is a model fault only when the call produced no model output. The call's time limit is the stage's remaining time budget, so a timeout after output is the stage's limit and stays the agent's.
- **F12.** `gates_last` is now built by `gates_last(state)`: a stage whose last entry failed only on gates (names stored in the history as `fail_gates`) that a later passing entry of another stage also checks reads true; `summary.json` has `gates_superseded` saying which. A record without gate names is never rewritten.
- **Latent fault found and fixed:** `fail_gates` was returned by the gate node but never declared in `State`, and LangGraph drops undeclared keys (checked on a small graph), so brief 246's failure signature always saw `None`. It is now declared. This changes the escalation streak signature (brief 214) from "no gate names" to the real names; no test failed on it, but a live run's escalation timing could differ.

## 310 replay (saved records, not a live run; `results/317_routing_stops/replay.json`)

| Run | Old stop | With the new code |
|---|---|---|
| p6 r3 | stage 2 refused; failure was stage 3's, routed to stage 2 on one RPT line; text "report gates", rtl role | **Route changes:** stays at stage 3 (all four lines are the constraints'). No stage 2 refusal; what stage 3's next visit finds is not in the record |
| p6 r2 | "simulate, design standards; owned by the rtl role; test_..." | Text becomes "last failing gate: check_constraints failed"; no role, no assertion. Routing and the stage 1 limit unchanged |
| p4 r3 | "other gates; owned by the rtl role" | Text names the line `rtl: did not run`; no role claimed in the replay (the record has no `sig`). Limit unchanged. The line's added reason is not in the record |
| p5 r3, p6 r1 | stage 3 limit | Unchanged (routing and text) |
| p4 r1, r2 (F12) | `gates_last` stage 2 false | True, if stage 2's failure was only the report gate as 310's report says (the records hold no gate names: an assumption); strict measure then 4 of 9 |

So the stop cause changes in p6 r3 (routing), and its text in p6 r2, p4 r3 and p6 r3; the other two stops stay as they were. The 314 gaps: low-memory refusal covered; `FDA_VIVADO_MAX` passed through.

## How it was verified

See the end of `_handoff/fpga_agent/progress/317.log` and the PR's CI (full agent suite, site tests, doccheck strict, test_105a, test_144, flow tests).

## What is illustrative

The replay: the records hold no per-visit history, so a changed route shows where the failure goes, not what the next visit would find. Model-fault patterns come from the shapes of API error text in the code and tests, not from a recorded live rate-limit reply (310's nine runs had none).

## Known gaps

- Overload/limit wording is matched by regular expression on the reply text; a new wording would be missed and charged as before.
- The `check` tool has no memory message with a needs figure; the flow's checks script has no memory preflight.
- A `claude_code blocked` stop still has no `stop_detail`.
- A route to an exhausted stage stops the run; it does not try the next-earliest owner with visits left.

## Gotchas

- LangGraph silently drops a key a node returns that `State` does not declare.
- Four flow tests failed on clean main (05n_floors, 125_lean_tier, 55_vhdl, 73_axi_profile); see the progress log for whether they still do.

## Follow-ups for the planner

- A live run near the usage limit would confirm the model-fault wording; none was made.
- Decide whether a route to an exhausted stage should fall to the next owner.

## Course impact

None.
