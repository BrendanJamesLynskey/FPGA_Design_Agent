# Brief 328 report: a resource hint before each heavy tool call, the actuals after it

Plain headline: **every Vivado build, every Verilator or Icarus simulation the agent runs, and the b96 xsim regression now write a hint before the call and the actuals after it to one journal; the offline check says the hint rule over-runs memory in about 1 run in 6 (typically by 4 %) and time in about 1 in 6 (typically by 1.3 times).**

Interview note: the flow now says what a heavy call should need before it starts and records what it used, with the wall time split into CPU, major faults, memory and CPU stall and heavy-slot wait, so a hint can be judged later. A hint is a forecast, not a promise, and a figure Linux does not give is `null`, never 0.
How to say it: "each heavy call leaves a hint and its actuals in one journal; on six days of recorded Vivado runs the 90th-percentile rule was over-run by 16 % of runs on memory and 17 % on time; the live journal has no entries yet."

Executor: Sonnet 5.5, 2026-12-18 (stamps from `date`). Branch `b328-hints` from main `2ae09ae6a` (brief 326 merged). Code only: no agent run, no model call, no board, no Vivado run (see Known gaps).

## Done

- Failing tests first: `flow/tests/test_328_call_hints.py` (27 tests), commit `c45bc1714` (first push, no `flow/call_hints.py` yet; one more commit `53b58a737` fixed the test file's own expectations before any code existed).
- `flow/call_hints.py` (standard library only): `CallHint` and `CallActuals` mirror a partner project's models field for field (the partner project's `resource_hints.py` at its commit `6d52cac`, noted in the docstring; no import of the partner project), plus the extra field `slot_wait_s`. `hint_for` (memory and time from this machine's history for the key: 0.9 nearest rank with 3 or more runs, 1.2 times the largest with 1 or 2, the existing `vivado_peak.py` estimate for a new Vivado design, pooled, default; the median and the quantile of wall time go in the line's `wall_summary`), `actuals_from_scope` (scope `cpu.stat` and `memory.peak`, `/usr/bin/time -v`, `/proc/<pid>/stat` and `io`, `/proc/pressure/{memory,cpu}` before and after), `slot_wait_from_samples`, a `ProcSampler`, a CLI (`begin`, `finish`, `run`, `backfill`).
- Wired: `flow/run_vivado.sh` (key `vivado:<design>:<variant>:<stop>`; the scope's anonymous peak from its existing poll; CPU, faults and block I/O from the `time -v` file it already wrote), `agent/core/runner.py` `LocalRunner` for the `simulate` and `axi_simulate` kinds (Verilator and Icarus), and the b96 xsim regression `designs/b96_kr260_10g/verif/uvm/scripts/run_regress.sh` through `python -m flow.call_hints run`. `FDA_CALL_HINTS` and `FDA_SLOT_PREFIX` are passed through the runner's environment filter. A write failure never fails the call (tested). The root `conftest.py` points the journal at `/dev/null` so no test writes the owner's file.
- Backfill (offline): the table below and `results/328_call_hints/`.
- Public: `docs/call_hints.md`, README row, site changes entry and merged-PR line, site regenerated.

## Backfill table (offline, from `vivado_samples.csv`; 1,505 Vivado runs)

Hints computed from the runs before each run, never written before the runs. Ratio = actual / hint; "typical overrun" = median ratio among runs that went over.

| hint source | runs | memory over hint | memory median ratio | memory typical overrun | time over hint | time median ratio | time typical overrun |
|---|---|---|---|---|---|---|---|
| all | 1505 | 16 % | 0.90 | 1.04 | 17 % | 0.63 | 1.31 |
| own history (3 or more) | 854 | 20 % | 0.97 | 1.02 | 13 % | 0.70 | 1.17 |
| few runs (1 or 2) | 250 | 12 % | 0.84 | 1.15 | 43 % | 0.93 | 1.33 |
| pooled | 400 | 8 % | 0.83 | 1.09 | 9 % | 0.20 | 1.74 |
| default | 1 | 0 % | 0.57 | - | 0 % | 0.18 | - |

Source: `results/328_call_hints/backfill.json` (written from `flow.call_hints.history_from_samples` and `backfill_table`; the README beside it has the six on-disk `run.json` summaries, in sample).

## How it was verified

- `python -m pytest -q flow/tests/test_328_call_hints.py`: the fields equal the partner project's list (a literal in the test, no import of the partner project), hint rules, `null` for a missing `/proc` value, cgroup and `time -v` parsing, slot-wait rows, the journal join by call id, a failing write, the CLI, a real child's CPU and memory seen by the sampler, `LocalRunner` writing a hint and actuals for a `simulate` call and nothing for a `lint` call, `bash -n` on both edited scripts, the backfill grouping. Result: see the PR's CI (run id below).
- The shell wiring was exercised by running its exact lines in a harness (a fake `time.txt`, a 1 s wait): one hint line (`source: declared`, 4608 MiB from `vivado_peak.py`'s rule) and one actuals line (peak 1500, utime 5.5, stime 1.5, majflt 3, read 51200 B, write 102400 B, pressure before and after, `slot_wait_s: null`).
- Backfill: `python -m flow.call_hints backfill` gives the same table (1,505 runs at the time).
- Not exercised: a real Vivado run through the edited `run_vivado.sh` (see Known gaps).

## What is illustrative

- The backfill is offline and in sample order; the six `run.json` rows are in sample (the run is in its own history) and show the arithmetic only.
- The 1024 MiB and 120 s defaults for a simulator are our assumption, not a measurement, and are replaced as soon as one call of that tool is recorded.

## Known gaps

- **No real Vivado run through the edited `run_vivado.sh`.** Both heavy slots were held (partner-project jobs) and the machine was at load 9.7 with 2 GiB free when I would have run it, so I did not queue ahead; the shell lines were run in a harness and `bash -n` plus the existing busy-refusal test (`agent/tests/test_314_vivado_busy.py`) pass. The first real build after the merge is the first live check; look for `call_hint.json` in the build folder and a line in `call_hints.jsonl`.
- Other xsim callers (`hil/rp_bus_sim/run_xsim.py`, the b96 `rm_gp_itch` scripts, `designs/b56a_gth_serdes/sim/run_xsim.sh`, `flow/assurance.py`, `flow/power_saif.py`) and cocotb run straight from pytest are not wired; `python -m flow.call_hints run ... -- <command>` wraps any of them.
- The simulation sampler is a lower bound within one second; a child still running at the last poll is not counted; `/proc/<pid>/io` misses pages served from the cache.
- `slot_wait_s` has the monitor's 5 s resolution and is `null` unless the caller sets `FDA_SLOT_PREFIX` (the slot text's prefix).
- The journal starts empty: every first hint is `declared` (Vivado) or `default`, and the key includes the stop step, so a call with a new stop step starts again.
- The Vivado key's memory is the scope's anonymous peak, while the cold-start estimate (`vivado_peak.py`) is a process's resident size plus 20 %.

## Gotchas

- `flow/call_hints.py` must stay standard-library only: the shell runs it with `python3 -m flow.call_hints` from the repository root, before any virtual environment is relied on.
- Do not edit `flow/run_vivado.sh` while a build runs (bash reads it as it runs); this branch's copy is separate from any running build's.
- `FDA_CALL_HINTS=/dev/null` turns recording off; unset, nothing is written unless `_handoff/fpga_agent/resources/` exists.

## Course impact

None (a measurement tool, no new technique for a lesson).

## Follow-ups for the planner

- Journal line (the planner keeps the journal): "2026-12-18, brief 328: every Vivado build, agent simulation and the b96 xsim regression now writes a resource hint before and its actuals after to `_handoff/fpga_agent/resources/call_hints.jsonl`; offline, the 0.9 rule was over-run on memory by 16 % of 1,505 recorded runs and on time by 17 %."
- After a few live calls, re-run `python -m flow.call_hints backfill` against the live journal rather than the process samples, and check the first real `run_vivado.sh` entry.
- Optionally wire the other xsim callers listed in Known gaps, and give the partner project the path of the journal and `docs/call_hints.md`.
- CI id, PR and head SHA: in the hand-back message.
