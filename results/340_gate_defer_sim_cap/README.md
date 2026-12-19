# Brief 340: the customer gate waits for evidence a later stage makes; simulate calls stop at a named cap

Code and tests only: no agent run, no Vivado, no board. Report: [reports/340_gate_defer_sim_cap_report.md](../../reports/340_gate_defer_sim_cap_report.md). Code: [flow/verif_gates.py](../../flow/verif_gates.py) (`trace_table`), [flow/traceability.py](../../flow/traceability.py) (`is_deferred`), [flow/customer_ledger.py](../../flow/customer_ledger.py) (`gate`), `agent/graph/run.py` (`trace_record`, `_customer_gate`), [agent/core/tools.py](../../agent/core/tools.py) (`simulate`), [flow/sim_watchdog.py](../../flow/sim_watchdog.py).

## Result, nulls first

- No live run was made. Nothing here shows that a p6 run now gets past stage 2; the stage 2 gate and the simulate cap are tested on records and on small benches only.
- The rule does not hide a real failure: a gate that ran and is false, a stage that ran without the named gate, and a method with no evidence at all still fail. At stage 9 nothing awaiting is deferred.
- 338's run: the customer gate listed 9 requirements at 12:35; the kept design (end state, 12:38) lists 3, all citing `post_route:setup`. With the stage 2 rule the end state has 0 customer-gate problems; at stage 9 it has the same 3 (the stage 9 gate then needs post-route timing). The 6 requirements that cite `post_synth_resources_in_range` were in the 12:35 list and are not in the end state: the gate file they read was rewritten at 12:38, so what value they saw at 12:35 cannot be recovered.
- 333's three attempt-1 runs: the gate result does not change (it stays failed on link and test problems); the problem count drops by 2, 7 and 9 at stage 2. The restart's two runs so far (no `customer_gate.json` yet) are unchanged.
- 332's five-run replay is unchanged (it uses no gate evidence).

## Measured

- Simulate wall time, from the call-hints journal (`_handoff/fpga_agent/resources/call_hints.jsonl`, 18 to 19 December 2026, runs of briefs 328 to 338, rows up to 12:40 on 19 December): 49 simulate calls; 42 finished in 7.5 to 96.6 s (median 38.2 s); 7 sat for the 1800 s tool limit. Cap chosen: 600 s (six times the slowest finished call, a third of the tool limit); coverage runs get twice that; never above 1500 s.
- A clock driven from a coroutine that wakes every 1 ps against `cocotb.clock.Clock` at 6.4 ns, same counter, Icarus, 20 us of simulated time ([measure_sim_cap.py](measure_sim_cap.py), [sim_cap_measured.json](sim_cap_measured.json)): the `Clock` bench finished in 2.7 s of wall time (build included); the 1 ps bench was still running when its 60 s cap passed, with the log's last simulation time at 0 ns (it logs nothing between the test's start and end) and, in the variant that logs every 100 ns, at 4,000 ns, so about 67 ns of simulated time per second of wall time.

## Records

- [replay.py](replay.py), [replay.json](replay.json): the stage 2 gate on each kept design with no stage (old rule), stage 2 and stage 9.
- [measure_sim_cap.py](measure_sim_cap.py), [sim_cap_measured.json](sim_cap_measured.json); [sim_durations.py](sim_durations.py), [sim_durations.json](sim_durations.json) (the journal figures above).

## Known gaps and limits

- The simulation time the stop message gives is the newest one in the simulator's log, not a live reading, so a bench that logs rarely reports a time well behind the real one (0 ns above).
- The stall stop (300 s with an unchanged logged time) can only fire after the log has shown a time once, so a long silent build is not a stall; the 600 s cap covers it.
- 338's end-state design is not the moment the gate ran (12:35); the replay isolates the rule by comparing the old and new rule on the same files.
- The journal's simulate rows are those of the agent's own calls; my test runs add rows after 12:40 that are left out of the figures.

## Reproduce

From the worktree root with the repository's Python: `python3 results/340_gate_defer_sim_cap/replay.py` (reads the run folders read-only and copies each design to `runs/<id>/<name>` for the replay, removed afterwards) and `python3 results/340_gate_defer_sim_cap/measure_sim_cap.py` (about two minutes).
