# 320: the four flow tests, the waiver lists and the report gates of later builds

Plain headline: **2 of the 18 saved 307 and 310 runs wrote RTL after the synthesis stage, where the synthesis-report gates did not run; they now run there too. The waiver, `translate_off` and flow-test changes are in code and tests.**

Code: `flow/waiver_trust.py`, `flow/gates.py`, `flow/verif_gates.py`, `flow/fsm_coverage.py`, `flow/standards_check.py`, `flow/checks/portable.py`, `flow/lean_tier.py`, `agent/graph/run.py`, `agent/graph/stages.py`, `agent/graph/built_check.py`. Tests: `flow/tests/test_320_waiver_trust.py`, `agent/tests/test_320_gates_and_files.py`. Report: [reports/320_flow_tests_waiver_lists_report.md](../../reports/320_flow_tests_waiver_lists_report.md).

## Records

- `recount.py` writes `recount.txt`: for each of the 18 saved runs, whether `rtl/*` was written at implementation, timing, power, DRC or configuration stage (`role_usage.jsonl`), and whether the run paused. Result: 2 of 18 runs (both paused: 307 p5 r1 and r2).

## Reproduce

Run the recount script from the repository root, then the two new test files with the private prompts available:

```
python3 results/320_flow_tests_waiver_lists/recount.py > results/320_flow_tests_waiver_lists/recount.txt
FDA_PROMPTS_DIR=<private prompts> FDA_PROMPTS_UNPINNED=1 python -m pytest flow/tests/test_320_waiver_trust.py agent/tests/test_320_gates_and_files.py
```

## Known gaps and limits

- The count is of files the roles wrote, not of gate failures; no saved run is re-scored.
- The later-build report gate was not seen in a live build (no Vivado); lint and `translate_off` are unchanged; `architecture.yaml` `crossings` and `<job>.rigour.yaml` entries are still agent-writable.
