# Call hints and actuals (brief 328)

Before each heavy tool call the flow writes down what it expects the call to need (a **hint**), and after the call what it actually used (the
**actuals**). Both go, one JSON line each, to `call_hints.jsonl`, joined by a call id. The records feed the planner's and the APL lane's resource
studies, and the hint for the next call of the same kind is computed from the actuals of the earlier ones. Code: `flow/call_hints.py` (standard
library only). Tests: `flow/tests/test_328_call_hints.py`. Report: `reports/328_call_hints_report.md`.

## Where the calls are recorded

| call | where | key (`tool:design:step`) | how the actuals are read |
|---|---|---|---|
| Vivado build | `flow/run_vivado.sh`, around the systemd scope | `vivado:designs/<name>:<variant>:<stop>` (`<stop>` is `$FDA_STOP_AFTER`, default `bitstream`) | scope's peak anonymous memory (the 2 s poll the script already ran), CPU and faults from `/usr/bin/time -v` |
| Verilator or Icarus simulation | the agent's `LocalRunner` (`agent/core/runner.py`), kinds `simulate` and `axi_simulate` | `<sim>:designs/<name>:simulate` (`-cov` with coverage) | a sampler polling the process group once a second |
| xsim regression | `designs/b96_kr260_10g/verif/uvm/scripts/run_regress.sh`, through `python -m flow.call_hints run` | `xsim:designs/b96_kr260_10g:pcs_uvm` | the wrapper's own child resource use plus the sampler |

Not recorded: a Vivado run served from the build cache (no Vivado runs), a build refused for the Vivado limit or low memory (nothing ran), other xsim
scripts under `designs/` and `hil/`, and cocotb run straight from pytest (CI and the owner's command line). `python -m flow.call_hints run --tool T
--key K -- <command>` wraps any other command the same way.

## The hint

`CallHint` has the fields of the APL model of the same name (commit 6d52cac of its `aplab/platform/resource_hints.py`), same names, units and defaults.

| field | meaning |
|---|---|
| `tool`, `key` | what the call is; calls with one key are expected to behave alike |
| `peak_mem_mb` | expected peak memory, MiB |
| `wall_s` | expected run time, seconds, **at the stated quantile** (not the median; the median is in the line's `wall_summary`) |
| `quantile` | 0.9: about one call in ten is expected to need more |
| `cores` | median CPU use of the earlier calls, in cores (at least 1) |
| `overhead_factor`, `bytes_up`, `bytes_down`, `can_wait_s` | kept for APL's model; always 1.0, 0, 0 and 3600 here (this flow does not offload) |
| `source` | `own_history`: 3 or more earlier calls with this key, the 0.9 nearest rank. `few_runs`: 1 or 2, 1.2 times the largest. `declared`: none, memory from the existing `vivado_peak.py` estimate (largest process memory seen for that design, plus 20 %) and time from the pooled or default value. `pooled`: none, the 0.9 rank over every earlier call of the same tool. `default`: nothing recorded (4096 MiB and 600 s for Vivado; 1024 MiB and 120 s for a simulator, our own assumption, not measured) |
| `n_history` | how many earlier calls the figure rests on |

What a user could get wrong:

- **A hint is a forecast, not a promise.** The heavy-slot rule (the declared peak plus 8 GiB free) stays in force whatever a hint says. In the offline
  backfill about one run in six went over its memory hint and one in six over its time hint.
- Only calls that **ended with exit code 0** count as history; a failed call's short wall time is not the tool's.
- The first Vivado hint for a new design is the existing `vivado_peak.py` estimate or the default, and says so in `source`.

## The actuals

`CallActuals` has the fields of APL's model, plus one extra, `slot_wait_s`. Every figure after `peak_mem_mb` and `wall_s` is what Linux gives without
root. **A value Linux did not give is `null` in the line, never 0**: a call with no `/proc/pressure` files has null stalls, not zero stalls.

| field | what it is, and what limits it |
|---|---|
| `peak_mem_mb` | Vivado: the scope's largest anonymous total (the figure the house rules judge by). Simulation: the largest sum of resident memory over the process group at a poll, a lower bound within a second. `null` if unknown |
| `wall_s` | start to end of the call as the wrapper saw it, including start-up of the tool |
| `utime_s`, `stime_s`, `cpu_pct` | user and system CPU seconds of the whole process tree and their share of wall time (100 = one core). Vivado: from `/usr/bin/time -v` (children included once they ended). Simulation: the group leader's own plus its ended children's time, so a child still running at the last poll is missed |
| `majflt` | major page faults: memory that had to be read back from disk |
| `read_bytes`, `write_bytes` | Vivado: file-system blocks in and out from `time -v`, times 512. Simulation: `/proc/<pid>/io` summed over live processes of the group; pages served from the cache never show |
| `psi_mem_stall_us_before` / `_after` | `/proc/pressure/memory` "some" total (microseconds) at the start and the end; the difference is the time some task stalled for memory. System-wide, not this call's own |
| `psi_cpu_stall_us_before` / `_after` | the same for `/proc/pressure/cpu`: time tasks waited for a CPU, which includes other sessions' jobs |
| `busy_at_start` | load average over the core count when the call started |
| `slot_wait_s` | **extra, not in APL's model.** Seconds from the call's `SLOT_WAIT` row to the `SLOT_WAIT_END` row of the heavy-slot monitor (`vivado_samples.csv`, written every 5 s, so 5 s resolution). 0 if the slot was free; `null` if the caller set no `FDA_SLOT_PREFIX` or the monitor saw no slot taken under that prefix |
| `queue_wait_s`, `startup_s`, `transfer_*`, `computing_s` | not filled (`null`) |

Pressure counters and CPU time are shared by everything on the machine; the split of a call's wall time into computing, waiting for a CPU, memory
stalls and heavy-slot wait is therefore indicative. The remainder (disk, licence and single-thread phases) is not measured.

## The file

`call_hints.jsonl` is in `_handoff/fpga_agent/resources/` (outside the repository); `$FDA_CALL_HINTS` moves it, and `FDA_CALL_HINTS=/dev/null` turns
recording off (the tests do this). Without the variable, nothing is written unless that folder exists. A write failure never fails a build or a
simulation. Lines:

```
{"event":"hint","call_id":"...","time":"...","tool":"vivado","key":"...","hint":{...CallHint...},"wall_summary":{"n":..,"median_s":..,"q_s":..,"quantile":0.9},"psi_before":{...},"busy_at_start":true}
{"event":"actuals","call_id":"...","time":"...","tool":"vivado","key":"...","ok":true,"exit_code":0,"actuals":{...CallActuals...}}
```

`python -m flow.call_hints backfill` prints what the hints would have been for the recorded Vivado processes in `vivado_samples.csv` (offline, from
the earlier runs only). Every simulator and xsim call before 2026-12-18 has no actuals; only the samples file knows about it.
