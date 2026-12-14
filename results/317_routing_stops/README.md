# Brief 317: routing by line, truthful stop text, machine faults apart, `gates_last`

Plain headline: **a mixed failure is now routed line by line to the earliest stage that owns a cause, a route to a stage with no visits left stops the run with that named, the stop text names the gate and line that failed, model rate, usage and overload faults and low-memory refusals stop the run as harness faults without a visit, and a later passing gate supersedes an earlier false in `gates_last`.**

Code: `agent/graph/stages.py` (`route_lines`, `classify`), `agent/graph/run.py` (`route_exhausted_stop`, `gates_last`, `gates_superseded`, `vivado_busy_fault_stop`), `agent/graph/repair.py` (`stop_diagnosis`), `agent/core/model_faults.py`, `agent/claude_code_arm/arm.py`, `agent/core/vivado_busy.py`, `agent/core/runner.py`, `flow/run_vivado.sh`. Tests: `agent/tests/test_317_routing_faults.py`. Report: [reports/317_routing_stops_faults_report.md](../../reports/317_routing_stops_faults_report.md).

## Records

- `replay.py` runs the new routing and stop text over the nine 310 run records and writes `replay.json`. A replay of saved records, not a live run. The records hold the last failed gate's lines (cut at 200 characters), not per-visit histories or gate names, so each replay rebuilds the last failed gate and the refused stage from `stop_detail`.
- Run it from the repo root with `PYTHONPATH=.`.
