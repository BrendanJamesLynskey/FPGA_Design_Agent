# 316: verify what is built (review 315 F1 and F3)

Plain headline: **RTL and other files stage 2 reads, changed after the last passing stage 2 gate, are checked again with stage 2's own checks before any later gate passes or the run pauses for the board; the agent's roles cannot write the files that excuse a finding. The review's count is confirmed: 5 of 9 paused runs in 307 and 310 had RTL written after their last stage 2 visit.**

Code: `agent/graph/built_check.py`, `RoleJail` in `agent/graph/roles.py`, `run.reverify_built` and `summary()` in `agent/graph/run.py`, `write_file` in `agent/core/tools.py`. Tests: `agent/tests/test_316_reverify.py`, `agent/tests/test_316_waiver_files.py`. Report: [reports/316_verify_what_is_built_report.md](../../reports/316_verify_what_is_built_report.md).

## Records

- `recount.py` writes `recount.txt`: for each of the 18 saved runs of 307 and 310, whether `rtl/*` was written after the last stage 2 visit (`role_usage.jsonl`: `files_changed` by file time, `files_written` by the file tool), whether the run paused, and any write of a waivers file.
- Result: 307 paused runs 4 of 5 had RTL written after stage 2; 310 paused runs 1 of 4. A waivers file was written by the Designer in 307 p5 r3, 307 p6 r3 and 310 p5 r2.

## Behaviour

- A passing stage 2 gate writes `build/verified_sources.json`. Stages 3 to 9 compare the files on disk with it; a difference runs lint, the model contract, simulation, the verification gates, standards, constants and the spec test on the current files first, writes a row to `reverify_built.jsonl` in the run directory, and either moves the record or fails the gate as `snapshot verification:` (routed to stage 2, no build).
- No role writes a waiver file or adds a waiver comment; proposals go to `waiver_proposals.yaml`, which no gate reads. `summary.json` has `waivers` (the file in force and its hash), `waiver_proposals`, `reverify_built` and `verified_sources_sha256`; the files are copied into the run directory.

## Reproduce

Run the recount script from the repository root, then the two new test files:

```
python3 results/316_verify_what_is_built/recount.py > results/316_verify_what_is_built/recount.txt
python -m pytest agent/tests/test_316_reverify.py agent/tests/test_316_waiver_files.py
```

## Known gaps and limits

- The recount cannot tell whether the last stage 2 visit passed, and `files_changed` counts a rewrite with the same bytes; the new check hashes content.
- The saved records do not hold the waivers file, so what 310 p5 r2 waived is unknown. Nothing here says any saved run would now pass or fail.
- Waiver lists inside files the Designer writes (`cdc_waivers`, `verif/testplan.yaml` waivers, `verif/fsm.yaml` waive) and `translate_off` pragmas are not covered; the report gates of a building stage are not re-run by the re-check; a failure at stage 5 retries stage 5. No Vivado, no board, no model run.
